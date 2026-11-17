import 'dart:async';
import 'package:flutter/material.dart';
import 'package:wakelock_plus/wakelock_plus.dart';
import 'package:satcom_mobile_perf/data/services/flight_sensors_service.dart';
import 'package:satcom_mobile_perf/data/services/network_benchmark_service.dart';
import 'package:satcom_mobile_perf/data/services/raw_flight_recorder_service.dart';
import 'package:satcom_mobile_perf/data/services/sgp4_orbital_service.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';
import 'package:satcom_mobile_perf/domain/models/network_metric.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';
import 'package:satcom_mobile_perf/ui/widgets/fused_compass_map_widget.dart';

class CockpitHomeScreen extends StatefulWidget {
  const CockpitHomeScreen({super.key});

  @override
  State<CockpitHomeScreen> createState() => _CockpitHomeScreenState();
}

class _CockpitHomeScreenState extends State<CockpitHomeScreen> {
  final _orbitalService = Sgp4OrbitalService();
  final _sensorsService = FlightSensorsService();
  final _netService = NetworkBenchmarkService();
  final _recorderService = RawFlightRecorderService();

  AttitudeState _attitude = AttitudeState(timestamp: DateTime.now());
  LiveNetworkMetric _netMetric = LiveNetworkMetric(timestamp: DateTime.now());
  List<SatellitePosition> _visibleSats = [];
  List<SatelliteFootprint> _footprints = [];
  final List<double> _kbpsHistory = [];

  // Configuration State
  String _selectedConstellation = 'Starlink';
  ServerEndpointPreset _selectedServerPreset = ServerEndpointPreset.presets.first;
  final TextEditingController _customServerCtrl =
      TextEditingController(text: '89.187.160.1');
  BandwidthPreset _selectedBandwidth = BandwidthPreset.fromId('100M');
  TestPhaseMode _selectedMode = TestPhaseMode.udpDownload;
  int _selectedDurationSec = 10; // 10s, 30s, 60s, 120s, 0 (Continu)

  String _statusBanner = 'Prêt — Acquisition capteurs passive';
  bool? _serverOnline;

  Timer? _orbitalAndRecordTimer;
  StreamSubscription<AttitudeState>? _attSub;
  StreamSubscription<LiveNetworkMetric>? _netSub;

  @override
  void initState() {
    super.initState();
    _initServices();
  }

  Future<void> _initServices() async {
    try {
      await WakelockPlus.enable();
    } catch (_) {}

    await _orbitalService.loadConstellation(_selectedConstellation);
    _recomputeOrbits();

    await _sensorsService.start();
    _attSub = _sensorsService.attitudeStream.listen((att) {
      if (mounted) {
        setState(() => _attitude = att);
      }
    });

    _netService.configureTarget(
      hostPort: _customServerCtrl.text,
      bandwidth: _selectedBandwidth,
    );
    _netService.startPingMonitor();
    _probeCurrentServer();

    _netSub = _netService.metricStream.listen((m) {
      if (!mounted) return;
      setState(() {
        _netMetric = m;
        _kbpsHistory.add(m.throughputKbps);
        if (_kbpsHistory.length > 60) {
          _kbpsHistory.removeAt(0);
        }
      });
    });

    // 1 Hz orbital propagation + continuous raw flight data recording tick
    _orbitalAndRecordTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      _recomputeOrbits();
      if (_recorderService.isRecording) {
        final primary = _visibleSats.isNotEmpty ? _visibleSats.first : null;
        final sample = CorrelatedSample.fromLive(
          att: _attitude,
          constellation: _selectedConstellation,
          primarySat: primary,
          allSats: _visibleSats,
          net: _netMetric,
        );
        _recorderService.recordSample(sample);
        if (mounted) setState(() {});
      }
    });
  }

  void _recomputeOrbits() {
    final res = _orbitalService.computeSkyAndFootprints(
      lat: _attitude.lat,
      lon: _attitude.lon,
      altM: _attitude.altM,
      headingDeg: _attitude.headingDeg,
      pitchDeg: _attitude.pitchDeg,
      rollDeg: _attitude.rollDeg,
      minElevationDeg: 5.0,
    );
    if (mounted) {
      setState(() {
        _visibleSats = res.visibleSatellites;
        _footprints = res.footprints;
      });
    }
  }

  Future<void> _probeCurrentServer() async {
    setState(() => _serverOnline = null);
    final res = await _netService.probeServer(hostPort: _customServerCtrl.text);
    if (mounted) {
      setState(() {
        _serverOnline = res.$1;
        _statusBanner = res.$3;
      });
    }
  }

  Future<void> _onConstellationChanged(String? newConst) async {
    if (newConst == null) return;
    setState(() {
      _selectedConstellation = newConst;
      _statusBanner = 'Chargement TLE $newConst...';
    });
    final cnt = await _orbitalService.loadConstellation(newConst);
    _recomputeOrbits();
    if (mounted) {
      setState(() {
        _statusBanner = '$newConst chargé ($cnt satellites)';
      });
    }
  }

  Future<void> _onStartSingleSelectedMode() async {
    _netService.configureTarget(
      hostPort: _customServerCtrl.text,
      bandwidth: _selectedBandwidth,
    );

    bool autoStartedRec = false;
    if (!_recorderService.isRecording) {
      _recorderService.startSession(
        tag: 'Vol_${_selectedConstellation}_${_selectedMode.code}',
      );
      autoStartedRec = true;
    }

    await _netService.runSingleMode(
      mode: _selectedMode,
      durationSeconds: _selectedDurationSec,
      bandwidth: _selectedBandwidth,
      onStatusUpdate: (s) {
        if (mounted) setState(() => _statusBanner = s);
      },
    );

    if (autoStartedRec && _recorderService.isRecording) {
      final paths = await _recorderService.stopAndExport();
      if (mounted && paths.$1 != null) {
        final fileName = paths.$1!.split('/').last;
        setState(() => _statusBanner = 'Enregistré : $fileName');
      }
    }
  }

  Future<void> _onStartFourModesSequentialSuite() async {
    _netService.configureTarget(
      hostPort: _customServerCtrl.text,
      bandwidth: _selectedBandwidth,
    );

    bool autoStartedRec = false;
    if (!_recorderService.isRecording) {
      _recorderService.startSession(
        tag: 'Vol_Suite4Modes_$_selectedConstellation',
      );
      autoStartedRec = true;
    }

    final phaseDur = _selectedDurationSec <= 0 ? 10 : _selectedDurationSec;
    await _netService.runSequentialFourModes(
      phaseDurationSeconds: phaseDur,
      bandwidth: _selectedBandwidth,
      onStatusUpdate: (s) {
        if (mounted) setState(() => _statusBanner = s);
      },
    );

    if (autoStartedRec && _recorderService.isRecording) {
      final paths = await _recorderService.stopAndExport();
      if (mounted && paths.$1 != null) {
        final fileName = paths.$1!.split('/').last;
        setState(() => _statusBanner = 'Suite 4 modes sauvée : $fileName');
      }
    }
  }

  Future<void> _onToggleManualRecord() async {
    if (_recorderService.isRecording) {
      final paths = await _recorderService.stopAndExport();
      if (mounted) {
        final fileName = paths.$1?.split('/').last ?? 'Session vide';
        setState(() => _statusBanner = 'Enregistrement brut exporté : $fileName');
      }
    } else {
      setState(() {
        _recorderService.startSession(
          tag: 'Vol_Continu_$_selectedConstellation',
        );
        _statusBanner = 'Enregistrement brut continu actif (1 Hz)...';
      });
    }
  }

  @override
  void dispose() {
    _orbitalAndRecordTimer?.cancel();
    _attSub?.cancel();
    _netSub?.cancel();
    _sensorsService.dispose();
    _netService.dispose();
    _customServerCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isRunning = _netService.isRunning;
    final isRec = _recorderService.isRecording;

    return Scaffold(
      backgroundColor: const Color(0xFF0B1120),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          child: Column(
            children: [
              // 1. Top Cockpit Header Bar: Constellation + Raw Recording + Share
              _buildTopHeader(isRec),
              const SizedBox(height: 6),

              // 2. Main Unified View: 2D Map + 360° Compass & Skyview Dome
              Expanded(
                child: FusedCompassMapWidget(
                  attitude: _attitude,
                  visibleSatellites: _visibleSats,
                  footprints: _footprints,
                  constellation: _selectedConstellation,
                  isBenchmarkRunning: isRunning,
                  onCalibrateTare: () {
                    _sensorsService.calibratePitchRollTare();
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Tare 0° appliquée (compensation support cabine)'),
                        duration: Duration(seconds: 2),
                      ),
                    );
                  },
                  onResetTare: () {
                    _sensorsService.resetTare();
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Tare réinitialisée (valeurs brutes capteurs)'),
                        duration: Duration(seconds: 2),
                      ),
                    );
                  },
                ),
              ),
              const SizedBox(height: 6),

              // 3. Live Network Metrics Strip (Kbps, RTT/Jitter, Loss/Retrans + Sparkline)
              _buildMetricsStrip(),
              const SizedBox(height: 6),

              // 4. Bottom Thumb-Friendly Control Deck (Server, Bandwidth 10K-10G, 4 Modes)
              _buildBottomControlDeck(isRunning),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTopHeader(bool isRec) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Row(
        children: [
          const Icon(Icons.satellite_alt, color: Color(0xFF38BDF8), size: 18),
          const SizedBox(width: 6),
          // Constellation Selector
          DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              value: _selectedConstellation,
              dropdownColor: const Color(0xFF1E293B),
              style: const TextStyle(
                color: Color(0xFFF8FAFC),
                fontWeight: FontWeight.bold,
                fontSize: 12.5,
              ),
              items: const ['Starlink', 'OneWeb', 'Iridium NEXT', 'GPS (NAVSTAR)']
                  .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                  .toList(),
              onChanged: _onConstellationChanged,
            ),
          ),
          IconButton(
            visualDensity: VisualDensity.compact,
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(minWidth: 28, minHeight: 28),
            tooltip: 'Mettre à jour TLE en ligne (CelesTrak)',
            icon: const Icon(Icons.sync, color: Color(0xFF38BDF8), size: 16),
            onPressed: () async {
              setState(() => _statusBanner = 'Mise à jour TLE CelesTrak...');
              final cnt = await _orbitalService.loadConstellation(
                _selectedConstellation,
                forceOnlineUpdate: true,
              );
              _recomputeOrbits();
              if (mounted) {
                setState(() => _statusBanner = 'TLE mis à jour ($cnt sats)');
              }
            },
          ),
          const Spacer(),
          // Raw Flight Recorder Toggle Button
          InkWell(
            onTap: _onToggleManualRecord,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(
                color: isRec ? const Color(0xFFDC2626) : const Color(0xFF334155),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    isRec ? Icons.stop_circle : Icons.fiber_manual_record,
                    color: Colors.white,
                    size: 14,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    isRec ? 'REC (${_recorderService.sampleCount})' : 'REC BRUT',
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(width: 6),
          // Share / Export CSV & JSON to PC
          InkWell(
            onTap: () async {
              final ok = await _recorderService.shareLastSessionFiles();
              if (!ok && mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text('Aucun fichier terminé à partager. Lancez un test ou REC d\'abord.'),
                  ),
                );
              }
            },
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
              decoration: BoxDecoration(
                color: const Color(0xFF1E293B),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: const Color(0xFF475569)),
              ),
              child: const Icon(Icons.ios_share, color: Color(0xFF38BDF8), size: 16),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMetricsStrip() {
    final kbps = _netMetric.throughputKbps;
    final rtt = _netMetric.rttMs;
    final jitter = _netMetric.jitterMs;
    final loss = _netMetric.packetLossPct;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Row(
        children: [
          // Throughput in Kbps
          Expanded(
            flex: 4,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'DÉBIT (${_netMetric.testType})',
                  style: const TextStyle(
                    color: Color(0xFF94A3B8),
                    fontSize: 9.5,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 1),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.baseline,
                  textBaseline: TextBaseline.alphabetic,
                  children: [
                    Text(
                      _formatKbpsValue(kbps),
                      style: const TextStyle(
                        color: Color(0xFF38BDF8),
                        fontSize: 19,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(width: 4),
                    const Text(
                      'Kbps',
                      style: TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          // RTT & Jitter
          Expanded(
            flex: 3,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'RTT / GIGUE',
                  style: TextStyle(
                    color: Color(0xFF94A3B8),
                    fontSize: 9.5,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 1),
                Text(
                  rtt >= 0 ? '${rtt.toStringAsFixed(0)} ms' : 'Timeout',
                  style: TextStyle(
                    color: rtt >= 0 ? const Color(0xFF34D399) : const Color(0xFFF87171),
                    fontSize: 15,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text(
                  'Jit: ${jitter.toStringAsFixed(1)} ms',
                  style: const TextStyle(color: Color(0xFF64748B), fontSize: 9.5),
                ),
              ],
            ),
          ),
          // Packet Loss & Retrans
          Expanded(
            flex: 3,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'PERTES / RETR',
                  style: TextStyle(
                    color: Color(0xFF94A3B8),
                    fontSize: 9.5,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 1),
                Text(
                  '${loss.toStringAsFixed(1)} %',
                  style: TextStyle(
                    color: loss > 2.0 ? const Color(0xFFF87171) : const Color(0xFFE2E8F0),
                    fontSize: 15,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text(
                  'Retr: ${_netMetric.retransmissions}',
                  style: const TextStyle(color: Color(0xFF64748B), fontSize: 9.5),
                ),
              ],
            ),
          ),
          // Mini Sparkline
          SizedBox(
            width: 65,
            height: 34,
            child: CustomPaint(
              painter: _SparklinePainter(_kbpsHistory),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildBottomControlDeck(bool isRunning) {
    return Container(
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF1E293B)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Row 1: Server Preset + Custom IP + Probe
          Row(
            children: [
              Icon(
                Icons.circle,
                size: 10,
                color: _serverOnline == null
                    ? const Color(0xFF94A3B8)
                    : (_serverOnline! ? const Color(0xFF22C55E) : const Color(0xFFEF4444)),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 5,
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF334155)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<ServerEndpointPreset>(
                      isExpanded: true,
                      value: _selectedServerPreset,
                      dropdownColor: const Color(0xFF1E293B),
                      style: const TextStyle(color: Color(0xFFF8FAFC), fontSize: 11.5),
                      items: ServerEndpointPreset.presets
                          .map((p) => DropdownMenuItem(
                                value: p,
                                child: Text(p.label, overflow: TextOverflow.ellipsis),
                              ))
                          .toList(),
                      onChanged: isRunning
                          ? null
                          : (p) {
                              if (p == null) return;
                              setState(() {
                                _selectedServerPreset = p;
                                if (p.id != 'custom') {
                                  _customServerCtrl.text = p.formatted;
                                  _netService.configureTarget(hostPort: p.formatted);
                                  _probeCurrentServer();
                                }
                              });
                            },
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 4,
                child: SizedBox(
                  height: 34,
                  child: TextField(
                    controller: _customServerCtrl,
                    enabled: !isRunning,
                    style: const TextStyle(color: Colors.white, fontSize: 11.5),
                    decoration: InputDecoration(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 8, vertical: 0),
                      filled: true,
                      fillColor: const Color(0xFF1E293B),
                      hintText: 'IP:Port',
                      hintStyle: const TextStyle(color: Color(0xFF64748B), fontSize: 11),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(6),
                        borderSide: const BorderSide(color: Color(0xFF334155)),
                      ),
                    ),
                    onSubmitted: (val) {
                      _netService.configureTarget(hostPort: val);
                      _probeCurrentServer();
                    },
                  ),
                ),
              ),
              const SizedBox(width: 5),
              InkWell(
                onTap: isRunning ? null : _probeCurrentServer,
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF38BDF8)),
                  ),
                  child: const Icon(Icons.network_check, color: Color(0xFF38BDF8), size: 16),
                ),
              ),
            ],
          ),
          const SizedBox(height: 7),

          // Row 2: Bandwidth Limit ComboBox (10K to 10G in Kbps) + Duration ComboBox
          Row(
            children: [
              const Text(
                'Débit :',
                style: TextStyle(
                  color: Color(0xFF94A3B8),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 6,
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF334155)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<BandwidthPreset>(
                      isExpanded: true,
                      value: _selectedBandwidth,
                      dropdownColor: const Color(0xFF1E293B),
                      style: const TextStyle(
                        color: Color(0xFF38BDF8),
                        fontSize: 11.5,
                        fontWeight: FontWeight.bold,
                      ),
                      items: BandwidthPreset.typicalPresets
                          .map((b) => DropdownMenuItem(
                                value: b,
                                child: Text(b.displayLabel, overflow: TextOverflow.ellipsis),
                              ))
                          .toList(),
                      onChanged: isRunning
                          ? null
                          : (b) {
                              if (b == null) return;
                              setState(() => _selectedBandwidth = b);
                            },
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              const Text(
                'Durée :',
                style: TextStyle(
                  color: Color(0xFF94A3B8),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 3,
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E293B),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: const Color(0xFF334155)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<int>(
                      isExpanded: true,
                      value: _selectedDurationSec,
                      dropdownColor: const Color(0xFF1E293B),
                      style: const TextStyle(color: Colors.white, fontSize: 11.5),
                      items: const [
                        DropdownMenuItem(value: 10, child: Text('10 s')),
                        DropdownMenuItem(value: 30, child: Text('30 s')),
                        DropdownMenuItem(value: 60, child: Text('60 s')),
                        DropdownMenuItem(value: 120, child: Text('120 s')),
                        DropdownMenuItem(value: 0, child: Text('Continu')),
                      ],
                      onChanged: isRunning
                          ? null
                          : (v) {
                              if (v != null) setState(() => _selectedDurationSec = v);
                            },
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 7),

          // Row 3: The 4 Operational Modes Selector (UDP DL | UDP UL | TCP DL | TCP UL)
          Row(
            children: TestPhaseMode.activeModes.map((mode) {
              final isSelected = _selectedMode == mode;
              final isActiveNow = isRunning && _netMetric.mode == mode;
              return Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 2),
                  child: InkWell(
                    onTap: isRunning ? null : () => setState(() => _selectedMode = mode),
                    child: Container(
                      padding: const EdgeInsets.symmetric(vertical: 7),
                      decoration: BoxDecoration(
                        color: isActiveNow
                            ? const Color(0xFF059669)
                            : (isSelected ? const Color(0xFF0284C7) : const Color(0xFF1E293B)),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(
                          color: isActiveNow
                              ? const Color(0xFF34D399)
                              : (isSelected ? const Color(0xFF38BDF8) : const Color(0xFF334155)),
                        ),
                      ),
                      alignment: Alignment.center,
                      child: Text(
                        mode.code.replaceAll('_', ' '),
                        style: TextStyle(
                          color: (isSelected || isActiveNow)
                              ? Colors.white
                              : const Color(0xFF94A3B8),
                          fontWeight: FontWeight.bold,
                          fontSize: 11,
                        ),
                      ),
                    ),
                  ),
                ),
              );
            }).toList(),
          ),
          const SizedBox(height: 7),

          // Row 4: Start Selected Mode / Sequential 4-Mode Suite / Stop
          if (!isRunning)
            Row(
              children: [
                Expanded(
                  flex: 5,
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: const Color(0xFF0284C7),
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
                    ),
                    onPressed: _onStartSingleSelectedMode,
                    icon: const Icon(Icons.play_arrow, size: 18),
                    label: Text(
                      'LANCER ${_selectedMode.code.replaceAll("_", " ")}',
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  flex: 5,
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: const Color(0xFF059669),
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
                    ),
                    onPressed: _onStartFourModesSequentialSuite,
                    icon: const Icon(Icons.playlist_play, size: 18),
                    label: const Text(
                      'SUITE 4 MODES',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                    ),
                  ),
                ),
              ],
            )
          else
            SizedBox(
              width: double.infinity,
              child: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(
                  backgroundColor: const Color(0xFFDC2626),
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(vertical: 10),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
                ),
                onPressed: _netService.stopTest,
                icon: const Icon(Icons.stop, size: 18),
                label: Text(
                  'ARRÊTER LE TEST ($_statusBanner)',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ),
        ],
      ),
    );
  }

  static String _formatKbpsValue(double kbps) {
    if (kbps <= 0) return '0.0';
    if (kbps < 100) return kbps.toStringAsFixed(1);
    final intVal = kbps.round().toString();
    final buf = StringBuffer();
    for (int i = 0; i < intVal.length; i++) {
      if (i > 0 && (intVal.length - i) % 3 == 0) {
        buf.write(' ');
      }
      buf.write(intVal[i]);
    }
    return buf.toString();
  }
}

class _SparklinePainter extends CustomPainter {
  final List<double> values;
  _SparklinePainter(this.values);

  @override
  void paint(Canvas canvas, Size size) {
    if (values.length < 2) return;
    double maxV = 10.0;
    for (final v in values) {
      if (v > maxV) maxV = v;
    }

    final path = Path();
    for (int i = 0; i < values.length; i++) {
      final x = (i / (values.length - 1)) * size.width;
      final y = size.height - (values[i] / maxV).clamp(0.0, 1.0) * (size.height - 4) - 2;
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
    }

    canvas.drawPath(
      path,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6
        ..color = const Color(0xFF38BDF8),
    );
  }

  @override
  bool shouldRepaint(covariant _SparklinePainter oldDelegate) => true;
}

