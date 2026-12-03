import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';
import 'package:satcom_mobile_perf/domain/models/network_metric.dart';

class ServerEndpointPreset {
  final String id;
  final String label;
  final String host;
  final int port;

  const ServerEndpointPreset({
    required this.id,
    required this.label,
    required this.host,
    this.port = 5201,
  });

  String get formatted => port == 5201 ? host : '$host:$port';

  static const List<ServerEndpointPreset> presets = [
    ServerEndpointPreset(
      id: 'jp_tokyo_hist',
      label: '🇯🇵 Tokyo (89.187.160.1)',
      host: '89.187.160.1',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'jp_tokyo_komagome',
      label: '🇯🇵 Tokyo HostHatch (:30001)',
      host: '23.249.60.154',
      port: 30001,
    ),
    ServerEndpointPreset(
      id: 'fr_paris_scaleway',
      label: '🇫🇷 Paris (ping.online.net)',
      host: 'ping.online.net',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'fr_paris_bouygues',
      label: '🇫🇷 Paris (Bouygues)',
      host: 'bouygues.testdebit.info',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'nl_ams_clouvider',
      label: '🇳🇱 Amsterdam (Clouvider 10G)',
      host: 'ams.speedtest.clouvider.net',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'de_fra_clouvider',
      label: '🇩🇪 Frankfurt (Clouvider 10G)',
      host: 'fra.speedtest.clouvider.net',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'us_he_ca',
      label: '🇺🇸 California (iperf.he.net)',
      host: 'iperf.he.net',
      port: 5201,
    ),
    ServerEndpointPreset(
      id: 'custom',
      label: '✏️ Serveur personnalisé...',
      host: '',
      port: 5201,
    ),
  ];
}

/// Async byte-stream reader over a TCP Socket (used for the iperf3 control channel).
class _SocketByteReader {
  final List<int> _buffer = [];
  final List<(int, Completer<Uint8List>)> _waiters = [];
  late final StreamSubscription<Uint8List> _sub;
  bool _closed = false;
  Object? _error;

  _SocketByteReader(Socket socket) {
    _sub = socket.listen(
      (Uint8List chunk) {
        _buffer.addAll(chunk);
        _drainWaiters();
      },
      onError: (Object err) {
        _error = err;
        _closed = true;
        _failWaiters(err);
      },
      onDone: () {
        _closed = true;
        _failWaiters(const SocketException('Control connection closed by remote iperf3 server'));
      },
      cancelOnError: true,
    );
  }

  void _drainWaiters() {
    while (_waiters.isNotEmpty && _buffer.length >= _waiters.first.$1) {
      final (needed, completer) = _waiters.removeAt(0);
      final out = Uint8List.fromList(_buffer.sublist(0, needed));
      _buffer.removeRange(0, needed);
      if (!completer.isCompleted) {
        completer.complete(out);
      }
    }
  }

  void _failWaiters(Object err) {
    while (_waiters.isNotEmpty) {
      final (_, completer) = _waiters.removeAt(0);
      if (!completer.isCompleted) {
        completer.completeError(err);
      }
    }
  }

  Future<Uint8List> readExact(int count, {Duration timeout = const Duration(seconds: 5)}) {
    if (_buffer.length >= count) {
      final out = Uint8List.fromList(_buffer.sublist(0, count));
      _buffer.removeRange(0, count);
      return Future.value(out);
    }
    if (_closed) {
      return Future.error(_error ?? const SocketException('Control connection closed'));
    }
    final completer = Completer<Uint8List>();
    _waiters.add((count, completer));
    return completer.future.timeout(timeout);
  }

  Future<int> readSignedByte({Duration timeout = const Duration(seconds: 5)}) async {
    final b = await readExact(1, timeout: timeout);
    final v = b[0];
    return v >= 128 ? v - 256 : v;
  }

  Future<Map<String, dynamic>> readJsonMessage({Duration timeout = const Duration(seconds: 5)}) async {
    final lenBytes = await readExact(4, timeout: timeout);
    final len = ByteData.sublistView(lenBytes).getUint32(0, Endian.big);
    if (len == 0 || len > 10 * 1024 * 1024) {
      return {};
    }
    final payload = await readExact(len, timeout: timeout);
    final decoded = jsonDecode(utf8.decode(payload, allowMalformed: true));
    return decoded is Map<String, dynamic> ? decoded : {};
  }

  Future<void> cancel() async {
    await _sub.cancel();
  }
}

/// Real-Time Network Benchmark Service for Mobile In-Flight Testing.
/// Implements the genuine **iperf3 wire protocol** (Control Channel + Cookie +
/// PARAM_EXCHANGE + CREATE_STREAMS + TCP/UDP Data Channel + TEST_END / EXCHANGE_RESULTS / IPERF_DONE)
/// in pure Dart, supporting all 4 modes: `UDP_DOWN`, `UDP_UP`, `TCP_DOWN`, `TCP_UP`.
class NetworkBenchmarkService {
  // iperf3 control channel state codes (from iperf_api.h)
  static const int _stateTestStart = 1;
  static const int _stateTestRunning = 2;
  static const int _stateTestEnd = 4;
  static const int _stateParamExchange = 9;
  static const int _stateCreateStreams = 10;
  static const int _stateExchangeResults = 13;
  static const int _stateDisplayResults = 14;
  static const int _stateIperfDone = 16;
  static const int _stateAccessDenied = -1;
  static const int _stateServerError = -2;

  LiveNetworkMetric _currentMetric = LiveNetworkMetric(timestamp: DateTime.now());
  LiveNetworkMetric get currentMetric => _currentMetric;

  final _metricController = StreamController<LiveNetworkMetric>.broadcast();
  Stream<LiveNetworkMetric> get metricStream => _metricController.stream;

  Timer? _pingTimer;
  bool _isRunning = false;
  bool _cancelRequested = false;
  bool get isRunning => _isRunning;

  String _serverHost = '89.187.160.1';
  int _serverPort = 5201;
  BandwidthPreset _bandwidthPreset = BandwidthPreset.fromId('100M');

  double? _lastRttMs;
  final math.Random _rng = math.Random();

  void configureTarget({required String hostPort, BandwidthPreset? bandwidth}) {
    final parsed = parseHostPort(hostPort);
    _serverHost = parsed.$1;
    _serverPort = parsed.$2;
    if (bandwidth != null) {
      _bandwidthPreset = bandwidth;
    }
    _currentMetric = _currentMetric.copyWith(
      serverHost: _serverHost,
      serverPort: _serverPort,
      targetBwKbps: _bandwidthPreset.kbps,
      targetBwLabel: _bandwidthPreset.id,
    );
  }

  static (String, int) parseHostPort(String input, {int defaultPort = 5201}) {
    final trimmed = input.trim();
    if (trimmed.isEmpty) return ('89.187.160.1', defaultPort);
    if (trimmed.contains(':') && !trimmed.startsWith('[')) {
      final parts = trimmed.split(':');
      final host = parts[0].trim();
      final port = int.tryParse(parts[1].trim()) ?? defaultPort;
      return (host, port);
    }
    return (trimmed, defaultPort);
  }

  /// Lightweight TCP reachability & RTT probe (only runs when no test is active).
  Future<(bool, double?, String)> probeServer({String? hostPort}) async {
    final target = hostPort != null ? parseHostPort(hostPort) : (_serverHost, _serverPort);
    final sw = Stopwatch()..start();
    try {
      final socket = await Socket.connect(
        target.$1,
        target.$2,
        timeout: const Duration(milliseconds: 1800),
      );
      sw.stop();
      socket.destroy();
      final rtt = sw.elapsedMicroseconds / 1000.0;
      return (true, rtt, 'Online (${rtt.toStringAsFixed(0)} ms)');
    } on SocketException catch (e) {
      sw.stop();
      return (false, null, 'Injoignable (${e.osError?.message ?? e.message})');
    } on TimeoutException {
      sw.stop();
      return (false, null, 'Timeout (${target.$1}:${target.$2})');
    } catch (e) {
      sw.stop();
      return (false, null, 'Erreur: $e');
    }
  }

  /// Starts continuous 1 Hz background RTT & Jitter monitoring when IDLE.
  /// Automatically pauses while a benchmark is running so it never opens stray
  /// connections to the iperf3 server port during an active session!
  void startPingMonitor() {
    _pingTimer?.cancel();
    _pingTimer = Timer.periodic(const Duration(seconds: 1), (_) async {
      if (_serverHost.isEmpty || _isRunning) return;
      final sw = Stopwatch()..start();
      try {
        final sock = await Socket.connect(
          _serverHost,
          _serverPort,
          timeout: const Duration(milliseconds: 1200),
        );
        sw.stop();
        sock.destroy();
        final rtt = sw.elapsedMicroseconds / 1000.0;
        final jitter = _lastRttMs != null ? (rtt - _lastRttMs!).abs() : 0.0;
        _lastRttMs = rtt;

        if (!_isRunning) {
          _currentMetric = _currentMetric.copyWith(
            timestamp: DateTime.now(),
            rttMs: double.parse(rtt.toStringAsFixed(1)),
            jitterMs: double.parse(jitter.toStringAsFixed(2)),
            packetLossPct: 0.0,
          );
          _metricController.add(_currentMetric);
        }
      } catch (_) {
        if (!_isRunning) {
          _currentMetric = _currentMetric.copyWith(
            timestamp: DateTime.now(),
            rttMs: -1.0,
            packetLossPct: 100.0,
          );
          _metricController.add(_currentMetric);
        }
      }
    });
  }

  /// Runs a single mode among the 4 modes (UDP_DOWN, UDP_UP, TCP_DOWN, TCP_UP).
  /// If [durationSeconds] <= 0, runs continuously in 30s renewable iperf3 sessions until [stopTest].
  Future<void> runSingleMode({
    required TestPhaseMode mode,
    required int durationSeconds,
    required BandwidthPreset bandwidth,
    void Function(String status)? onStatusUpdate,
  }) async {
    if (_isRunning || mode == TestPhaseMode.idle) return;
    _isRunning = true;
    _cancelRequested = false;
    _bandwidthPreset = bandwidth;

    onStatusUpdate?.call('En cours : ${mode.label} (${bandwidth.id})');
    final isContinuous = durationSeconds <= 0;

    if (isContinuous) {
      while (!_cancelRequested) {
        await _executeIperf3Phase(mode, 30, bandwidth, onStatusUpdate: onStatusUpdate);
        if (!_cancelRequested) {
          await Future.delayed(const Duration(milliseconds: 300));
        }
      }
    } else {
      await _executeIperf3Phase(mode, durationSeconds, bandwidth, onStatusUpdate: onStatusUpdate);
    }

    _isRunning = false;
    _currentMetric = _currentMetric.copyWith(
      timestamp: DateTime.now(),
      mode: TestPhaseMode.idle,
      testType: 'IDLE',
      throughputKbps: 0.0,
      rawStatus: _cancelRequested ? 'Arrêté' : 'Terminé',
    );
    _metricController.add(_currentMetric);
    onStatusUpdate?.call(_cancelRequested ? 'Test arrêté' : 'Prêt');
  }

  /// Runs a continuous Time-Division Multiplexed (Round-Robin) cycle across all 4 modes
  /// (`UDP_DOWN` -> `UDP_UP` -> `TCP_DOWN` -> `TCP_UP`, [sliceSeconds] per mode, default 3s)
  /// until [stopTest] is called.
  Future<void> runContinuousAutoCycleFourModes({
    required BandwidthPreset bandwidth,
    int sliceSeconds = 3,
    void Function(String status)? onStatusUpdate,
  }) async {
    if (_isRunning) return;
    _isRunning = true;
    _cancelRequested = false;
    _bandwidthPreset = bandwidth;

    const phases = TestPhaseMode.activeModes;
    int cycleIdx = 0;

    while (!_cancelRequested) {
      final mode = phases[cycleIdx % phases.length];
      cycleIdx++;
      onStatusUpdate?.call('AUTO 4 MODES • ${mode.code} (${bandwidth.id})');
      await _executeIperf3Phase(mode, sliceSeconds, bandwidth, onStatusUpdate: onStatusUpdate);
      if (!_cancelRequested) {
        // Brief pause so remote iperf3 server releases its single-client slot cleanly
        await Future.delayed(const Duration(milliseconds: 250));
      }
    }

    _isRunning = false;
    _currentMetric = _currentMetric.copyWith(
      timestamp: DateTime.now(),
      mode: TestPhaseMode.idle,
      testType: 'IDLE',
      throughputKbps: 0.0,
      rawStatus: 'Arrêté',
    );
    _metricController.add(_currentMetric);
    onStatusUpdate?.call('Prêt');
  }

  void stopTest() {
    _cancelRequested = true;
  }

  Uint8List _generateIperf3Cookie() {
    const chars = 'abcdefghijklmnopqrstuvwxyz0123456789';
    final bytes = Uint8List(37);
    for (int i = 0; i < 36; i++) {
      bytes[i] = chars.codeUnitAt(_rng.nextInt(chars.length));
    }
    bytes[36] = 0; // Null terminator required by iperf3 COOKIE_SIZE = 37
    return bytes;
  }

  void _writeControlJson(Socket ctrl, Map<String, dynamic> obj) {
    final jsonBytes = utf8.encode(jsonEncode(obj));
    final header = ByteData(4)..setUint32(0, jsonBytes.length, Endian.big);
    ctrl.add(header.buffer.asUint8List());
    ctrl.add(jsonBytes);
  }

  /// Executes a single genuine iperf3 protocol session for [mode] over [durationSeconds].
  Future<void> _executeIperf3Phase(
    TestPhaseMode mode,
    int durationSeconds,
    BandwidthPreset bw, {
    void Function(String status)? onStatusUpdate,
  }) async {
    _currentMetric = _currentMetric.copyWith(
      timestamp: DateTime.now(),
      mode: mode,
      testType: mode.code,
      targetBwKbps: bw.kbps,
      targetBwLabel: bw.id,
      throughputKbps: 0.0,
      retransmissions: 0,
      rawStatus: 'Connecting ${mode.code}...',
    );
    _metricController.add(_currentMetric);

    Socket? ctrlSock;
    _SocketByteReader? ctrlReader;
    Socket? tcpDataSock;
    RawDatagramSocket? udpDataSock;
    StreamSubscription<RawSocketEvent>? udpSingleSub;
    void Function(Datagram dg)? onUdpDatagram;

    final isUdp = mode.protocol == 'UDP';
    final isReverse = mode.direction == 'DOWNLOAD';
    final targetBps = (bw.kbps * 1000.0).round();
    final blockLen = isUdp ? (bw.kbps < 100 ? 256 : 1200) : 65536;

    try {
      // 1. Open iperf3 Control Connection & measure TCP Handshake RTT
      final swConnect = Stopwatch()..start();
      ctrlSock = await Socket.connect(
        _serverHost,
        _serverPort,
        timeout: const Duration(seconds: 3),
      );
      swConnect.stop();
      ctrlSock.setOption(SocketOption.tcpNoDelay, true);

      final handshakeRtt = swConnect.elapsedMicroseconds / 1000.0;
      final jitterEst = _lastRttMs != null ? (handshakeRtt - _lastRttMs!).abs() : 0.0;
      _lastRttMs = handshakeRtt;
      _currentMetric = _currentMetric.copyWith(
        rttMs: double.parse(handshakeRtt.toStringAsFixed(1)),
        jitterMs: double.parse(jitterEst.toStringAsFixed(2)),
      );

      ctrlReader = _SocketByteReader(ctrlSock);

      // 2. Send 37-byte cookie on control channel
      final cookie = _generateIperf3Cookie();
      ctrlSock.add(cookie);
      await ctrlSock.flush().timeout(const Duration(seconds: 2), onTimeout: () {});

      // 3. Wait for server state: expect PARAM_EXCHANGE (9)
      final state1 = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 3));
      if (state1 == _stateAccessDenied) {
        onStatusUpdate?.call('Serveur iperf3 occupé (mono-client) — nouvelle tentative...');
        _currentMetric = _currentMetric.copyWith(
          timestamp: DateTime.now(),
          rawStatus: 'Serveur occupé (ACCESS_DENIED)',
        );
        _metricController.add(_currentMetric);
        await Future.delayed(const Duration(seconds: 2));
        return;
      }
      if (state1 == _stateServerError) {
        throw const SocketException('Serveur iperf3 a renvoyé SERVER_ERROR (-2)');
      }
      if (state1 != _stateParamExchange) {
        throw SocketException('Unexpected iperf3 state $state1 (expected PARAM_EXCHANGE=9)');
      }

      // 4. Send JSON test parameters (iperf3 PARAM_EXCHANGE)
      final params = <String, dynamic>{
        if (isUdp) 'udp': true else 'tcp': true,
        'omit': 0,
        'time': durationSeconds,
        'parallel': 1,
        'len': blockLen,
        'bandwidth': targetBps,
        if (isReverse) 'reverse': true,
        'pacing_timer': 1000,
        'client_version': '3.16',
      };
      _writeControlJson(ctrlSock, params);
      await ctrlSock.flush().timeout(const Duration(seconds: 2), onTimeout: () {});

      // 5. Wait for CREATE_STREAMS (10)
      final state2 = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 3));
      if (state2 != _stateCreateStreams) {
        throw SocketException('Unexpected iperf3 state $state2 (expected CREATE_STREAMS=10)');
      }

      // 6. Open the Data Stream (TCP or UDP) and send the matching cookie / UDP connect packet
      final destIp = ctrlSock.remoteAddress;
      if (isUdp) {
        udpDataSock = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
        final ackCompleter = Completer<void>();
        onUdpDatagram = (Datagram dg) {
          if (dg.data.isNotEmpty && !ackCompleter.isCompleted) {
            ackCompleter.complete();
          }
        };
        // Keep ONE single subscription on the RawDatagramSocket for its entire lifetime
        udpSingleSub = udpDataSock.listen((RawSocketEvent ev) {
          if (ev == RawSocketEvent.read) {
            while (true) {
              final dg = udpDataSock?.receive();
              if (dg == null) break;
              onUdpDatagram?.call(dg);
            }
          }
        });
        final udpConnectBuf = ByteData(4)..setUint32(0, 123456789, Endian.big);
        for (int tries = 0; tries < 3 && !ackCompleter.isCompleted; tries++) {
          udpDataSock.send(udpConnectBuf.buffer.asUint8List(), destIp, _serverPort);
          try {
            await ackCompleter.future.timeout(const Duration(milliseconds: 500));
          } on TimeoutException {
            // retry UDP connect packet
          }
        }
        onUdpDatagram = null;
      } else {
        tcpDataSock = await Socket.connect(
          destIp,
          _serverPort,
          timeout: const Duration(seconds: 3),
        );
        tcpDataSock.setOption(SocketOption.tcpNoDelay, true);
        tcpDataSock.add(cookie);
        await tcpDataSock.flush().timeout(const Duration(seconds: 2), onTimeout: () {});
      }

      // 7. Read TEST_START (1) and TEST_RUNNING (2) from control channel
      int ctrlState = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 3));
      if (ctrlState == _stateTestStart) {
        ctrlState = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 3));
      }
      if (ctrlState != _stateTestRunning) {
        throw SocketException('Unexpected iperf3 state $ctrlState (expected TEST_RUNNING=2)');
      }

      // 8. Execute active Data Transfer for `durationSeconds` (or until cancelled)
      int totalBytes = 0;
      int totalPackets = 0;
      int lostPackets = 0;
      double measuredJitterMs = _currentMetric.jitterMs;

      final endTime = DateTime.now().add(Duration(seconds: durationSeconds));

      if (!isUdp && tcpDataSock != null) {
        totalBytes = await _runIperf3TcpDataLoop(
          dataSock: tcpDataSock,
          mode: mode,
          isReverse: isReverse,
          targetKbps: bw.kbps,
          blockLen: blockLen,
          endTime: endTime,
        );
      } else if (isUdp && udpDataSock != null) {
        final udpRes = await _runIperf3UdpDataLoop(
          udpSock: udpDataSock,
          setDatagramHandler: (handler) => onUdpDatagram = handler,
          destAddr: destIp,
          mode: mode,
          isReverse: isReverse,
          targetKbps: bw.kbps,
          dgramLen: blockLen,
          endTime: endTime,
        );
        totalBytes = udpRes.$1;
        totalPackets = udpRes.$2;
        lostPackets = udpRes.$3;
        measuredJitterMs = udpRes.$4;
      }

      // 9. Clean iperf3 Teardown: Send TEST_END (4) on control channel so server frees slot cleanly!
      try {
        ctrlSock.add(Uint8List.fromList([_stateTestEnd]));
        await ctrlSock.flush().timeout(const Duration(seconds: 1), onTimeout: () {});

        // Wait for EXCHANGE_RESULTS (13) and send minimal client stats JSON
        final nextSt = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 2));
        if (nextSt == _stateExchangeResults) {
          final clientResults = {
            'cpu_util_total': 1.0,
            'cpu_util_user': 0.5,
            'cpu_util_system': 0.5,
            'sender_has_retransmits': 0,
            'streams': [
              {
                'id': 1,
                'bytes': totalBytes,
                'retransmits': -1,
                'jitter': measuredJitterMs / 1000.0,
                'errors': lostPackets,
                'packets': totalPackets,
                'start_time': 0.0,
                'end_time': durationSeconds.toDouble(),
              }
            ],
          };
          _writeControlJson(ctrlSock, clientResults);
          await ctrlSock.flush().timeout(const Duration(seconds: 1), onTimeout: () {});

          final srvResults = await ctrlReader.readJsonMessage(timeout: const Duration(seconds: 2));
          final streams = srvResults['streams'];
          if (isUdp && !isReverse && streams is List && streams.isNotEmpty) {
            final st0 = streams.first as Map<String, dynamic>;
            final srvPkts = (st0['packets'] as num?)?.toInt() ?? 0;
            final srvErrs = (st0['errors'] as num?)?.toInt() ?? 0;
            final srvJitSec = (st0['jitter'] as num?)?.toDouble() ?? 0.0;
            if (srvPkts > 0) {
              final realLoss = ((srvErrs / srvPkts) * 100.0).clamp(0.0, 100.0);
              _currentMetric = _currentMetric.copyWith(
                timestamp: DateTime.now(),
                jitterMs: double.parse((srvJitSec * 1000.0).toStringAsFixed(2)),
                packetLossPct: double.parse(realLoss.toStringAsFixed(2)),
              );
              _metricController.add(_currentMetric);
            }
          }

          final dispSt = await ctrlReader.readSignedByte(timeout: const Duration(seconds: 2));
          if (dispSt == _stateDisplayResults) {
            ctrlSock.add(Uint8List.fromList([_stateIperfDone]));
            await ctrlSock.flush().timeout(const Duration(seconds: 1), onTimeout: () {});
          }
        }
      } catch (_) {
        // Ignore non-fatal teardown timeout
      }
    } catch (e) {
      _currentMetric = _currentMetric.copyWith(
        timestamp: DateTime.now(),
        rawStatus: 'Erreur ${mode.code}: $e',
      );
      _metricController.add(_currentMetric);
      await Future.delayed(const Duration(milliseconds: 500));
    } finally {
      // Always destroy sockets FIRST before cancelling listeners so teardown can never hang
      onUdpDatagram = null;
      tcpDataSock?.destroy();
      udpDataSock?.close();
      ctrlSock?.destroy();
      try {
        await udpSingleSub?.cancel().timeout(const Duration(milliseconds: 300), onTimeout: () {});
      } catch (_) {}
      try {
        await ctrlReader?.cancel().timeout(const Duration(milliseconds: 300), onTimeout: () {});
      } catch (_) {}
    }
  }

  /// Runs the TCP Data Socket loop (real client->server upload OR real server->client download).
  Future<int> _runIperf3TcpDataLoop({
    required Socket dataSock,
    required TestPhaseMode mode,
    required bool isReverse,
    required double targetKbps,
    required int blockLen,
    required DateTime endTime,
  }) async {
    int totalBytes = 0;
    int intervalBytes = 0;
    bool socketClosed = false;

    final sub = dataSock.listen(
      (Uint8List chunk) {
        if (isReverse) {
          intervalBytes += chunk.length;
          totalBytes += chunk.length;
        }
      },
      onError: (_) {
        socketClosed = true;
      },
      onDone: () {
        socketClosed = true;
      },
      cancelOnError: true,
    );

    final chunkSize = targetKbps <= 500
        ? 1024
        : (targetKbps <= 10000 ? 8192 : math.min(blockLen, 32768));
    final payload = Uint8List(chunkSize);
    for (int i = 0; i < chunkSize; i++) {
      payload[i] = 0x41 + (i % 26);
    }

    final bytesPerSecTarget = (targetKbps * 1000.0) / 8.0;
    final bytesPerSlice = math.max(128.0, bytesPerSecTarget / 20.0);
    var lastReport = DateTime.now();

    try {
      while (!_cancelRequested && !socketClosed && DateTime.now().isBefore(endTime)) {
        final sliceStart = DateTime.now();

        if (!isReverse) {
          // TCP UPLOAD: pace writes cleanly and flush periodically
          int sentInSlice = 0;
          while (sentInSlice < bytesPerSlice && !_cancelRequested && !socketClosed) {
            final rem = (bytesPerSlice - sentInSlice).ceil().clamp(128, chunkSize);
            dataSock.add(rem == chunkSize ? payload : payload.sublist(0, rem));
            sentInSlice += rem;
            intervalBytes += rem;
            totalBytes += rem;
          }
          // Backpressure flush so we measure real network throughput, not local RAM buffering
          await dataSock.flush().timeout(const Duration(seconds: 2), onTimeout: () {});
        }

        final now = DateTime.now();
        final dtSec = now.difference(lastReport).inMilliseconds / 1000.0;
        if (dtSec >= 0.5) {
          final measuredKbps = (intervalBytes * 8.0) / (dtSec * 1000.0);
          _currentMetric = _currentMetric.copyWith(
            timestamp: now,
            mode: mode,
            testType: mode.code,
            throughputKbps: double.parse(measuredKbps.toStringAsFixed(1)),
            packetLossPct: 0.0,
          );
          _metricController.add(_currentMetric);
          intervalBytes = 0;
          lastReport = now;
        }

        final elapsedMs = DateTime.now().difference(sliceStart).inMilliseconds;
        if (elapsedMs < 50) {
          await Future.delayed(Duration(milliseconds: 50 - elapsedMs));
        }
      }
    } finally {
      await sub.cancel();
    }

    return totalBytes;
  }

  /// Runs the UDP Data Socket loop (real client->server upload OR real server->client download
  /// with sequence-number loss & RFC-1889 jitter calculation).
  Future<(int, int, int, double)> _runIperf3UdpDataLoop({
    required RawDatagramSocket udpSock,
    required void Function(void Function(Datagram dg)? handler) setDatagramHandler,
    required InternetAddress destAddr,
    required TestPhaseMode mode,
    required bool isReverse,
    required double targetKbps,
    required int dgramLen,
    required DateTime endTime,
  }) async {
    int totalBytes = 0;
    int intervalBytes = 0;
    int totalPackets = 0;
    int intervalPackets = 0;
    int lostPacketsTotal = 0;
    int intervalLost = 0;

    int? lastRxSeq;
    double? lastTransitMs;
    double jitterMs = 0.0;

    setDatagramHandler((Datagram dg) {
      if (!isReverse) return;

      final data = dg.data;
      intervalBytes += data.length;
      totalBytes += data.length;
      totalPackets++;
      intervalPackets++;

      if (data.length >= 12) {
        final bd = ByteData.sublistView(data);
        final txSec = bd.getUint32(0, Endian.big);
        final txUsec = bd.getUint32(4, Endian.big);
        final seq = bd.getUint32(8, Endian.big);

        if (lastRxSeq != null && seq > lastRxSeq! + 1) {
          final gap = seq - lastRxSeq! - 1;
          if (gap < 10000) {
            lostPacketsTotal += gap;
            intervalLost += gap;
          }
        }
        if (lastRxSeq == null || seq > lastRxSeq!) {
          lastRxSeq = seq;
        }

        // RFC-1889 Jitter estimator
        final rxTimeMs = DateTime.now().microsecondsSinceEpoch / 1000.0;
        final txTimeMs = txSec * 1000.0 + txUsec / 1000.0;
        final transitMs = rxTimeMs - txTimeMs;
        if (lastTransitMs != null) {
          final d = (transitMs - lastTransitMs!).abs();
          jitterMs += (d - jitterMs) / 16.0;
        }
        lastTransitMs = transitMs;
      }
    });

    final payload = Uint8List(math.max(16, dgramLen));
    final bytesPerSecTarget = (targetKbps * 1000.0) / 8.0;
    final bytesPerSlice = math.max(dgramLen.toDouble(), bytesPerSecTarget / 20.0);
    var lastReport = DateTime.now();
    int txSeq = 0;
    int txSendErrors = 0;

    try {
      while (!_cancelRequested && DateTime.now().isBefore(endTime)) {
        final sliceStart = DateTime.now();

        if (!isReverse) {
          int sentInSlice = 0;
          while (sentInSlice < bytesPerSlice && !_cancelRequested) {
            txSeq++;
            final us = DateTime.now().microsecondsSinceEpoch;
            final bd = ByteData.sublistView(payload);
            bd.setUint32(0, us ~/ 1000000, Endian.big);
            bd.setUint32(4, us % 1000000, Endian.big);
            bd.setUint32(8, txSeq, Endian.big);

            final written = udpSock.send(payload, destAddr, _serverPort);
            totalPackets++;
            intervalPackets++;
            if (written > 0) {
              sentInSlice += written;
              intervalBytes += written;
              totalBytes += written;
            } else {
              txSendErrors++;
              break;
            }
          }
        }

        final now = DateTime.now();
        final dtSec = now.difference(lastReport).inMilliseconds / 1000.0;
        if (dtSec >= 0.5) {
          final measuredKbps = (intervalBytes * 8.0) / (dtSec * 1000.0);
          double lossPct = 0.0;
          if (isReverse) {
            final expected = intervalPackets + intervalLost;
            lossPct = expected > 0 ? ((intervalLost / expected) * 100.0).clamp(0.0, 100.0) : 0.0;
          } else {
            lossPct = intervalPackets > 0
                ? ((txSendErrors / intervalPackets) * 100.0).clamp(0.0, 100.0)
                : 0.0;
          }

          _currentMetric = _currentMetric.copyWith(
            timestamp: now,
            mode: mode,
            testType: mode.code,
            throughputKbps: double.parse(measuredKbps.toStringAsFixed(1)),
            jitterMs: double.parse(jitterMs.toStringAsFixed(2)),
            packetLossPct: double.parse(lossPct.toStringAsFixed(2)),
          );
          _metricController.add(_currentMetric);

          intervalBytes = 0;
          intervalPackets = 0;
          intervalLost = 0;
          txSendErrors = 0;
          lastReport = now;
        }

        final elapsedMs = DateTime.now().difference(sliceStart).inMilliseconds;
        if (elapsedMs < 50) {
          await Future.delayed(Duration(milliseconds: 50 - elapsedMs));
        }
      }
    } finally {
      setDatagramHandler(null);
    }

    return (totalBytes, totalPackets, lostPacketsTotal, jitterMs);
  }

  void dispose() {
    _pingTimer?.cancel();
    _cancelRequested = true;
    _metricController.close();
  }
}
