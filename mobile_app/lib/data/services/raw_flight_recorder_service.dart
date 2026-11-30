import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';

/// Raw Flight Telemetry Recorder ("Black-Box" Philosophy).
/// Thread/async-safe export pipeline:
/// - Snapshots samples immediately upon STOP so data can never be lost or cleared mid-export.
/// - Limits `all_visible_satellites` to the top 8 relevant satellites so JSON files remain compact.
/// - Awaits any ongoing compression if the user taps "Exporter .tar.gz" right after STOP.
class RawFlightRecorderService {
  final List<CorrelatedSample> _samples = [];
  bool _isRecording = false;
  bool _isExporting = false;
  DateTime? _sessionStartTime;
  String _sessionTag = 'Flight_Raw_Bench';

  Future<String?>? _ongoingExportFuture;

  String? lastExportedTarGzPath;
  String? lastExportedCsvPath;
  String? lastExportedJsonPath;
  int lastRawBytes = 0;
  int lastCompressedBytes = 0;

  bool get isRecording => _isRecording;
  bool get isExporting => _isExporting;
  int get sampleCount => _samples.length;
  DateTime? get sessionStartTime => _sessionStartTime;

  void startSession({String tag = 'Flight_Raw_Bench'}) {
    _samples.clear();
    _sessionTag = tag.replaceAll(RegExp(r'[^a-zA-Z0-9_\-]'), '_');
    _sessionStartTime = DateTime.now().toUtc();
    _isRecording = true;
  }

  void recordSample(CorrelatedSample sample) {
    if (!_isRecording) return;
    _samples.add(sample);
  }

  /// Stops recording immediately, snapshots collected samples in memory,
  /// and compresses CSV + JSON into `.tar.gz`.
  /// If an export is already running, returns the ongoing Future.
  Future<String?> stopAndExportCompressed() {
    if (_ongoingExportFuture != null) {
      return _ongoingExportFuture!;
    }
    _isRecording = false;
    if (_samples.isEmpty) return Future.value(null);

    // Take an immutable snapshot immediately so _samples can never be lost
    final snapshotSamples = List<CorrelatedSample>.from(_samples);
    final snapshotTag = _sessionTag;
    final snapshotStart = _sessionStartTime ?? DateTime.now().toUtc();

    _isExporting = true;
    _ongoingExportFuture = _performExport(
      snapshotSamples,
      snapshotTag,
      snapshotStart,
    ).whenComplete(() {
      _isExporting = false;
      _ongoingExportFuture = null;
    });

    return _ongoingExportFuture!;
  }

  Future<String?> _performExport(
    List<CorrelatedSample> samples,
    String sessionTag,
    DateTime startTimeUtc,
  ) async {
    try {
      final dir = await getApplicationDocumentsDirectory();
      final ts = _formatTimestamp(startTimeUtc);
      final baseName = '${sessionTag}_$ts';

      final csvFileName = '$baseName.csv';
      final jsonFileName = '$baseName.json';
      final tarGzFile = File('${dir.path}/$baseName.tar.gz');
      final csvFile = File('${dir.path}/$csvFileName');
      final jsonFile = File('${dir.path}/$jsonFileName');

      // 1. Build CSV payload (78 positional, angular, kinematic, RF & network columns)
      final csvBuffer = StringBuffer();
      csvBuffer.writeln(CorrelatedSample.csvHeaders.join(','));
      for (final s in samples) {
        final row = s.toCsvRow().map((val) {
          if (val == null) return '';
          final str = val.toString();
          if (str.contains(',') || str.contains('"') || str.contains('\n')) {
            return '"${str.replaceAll('"', '""')}"';
          }
          return str;
        }).join(',');
        csvBuffer.writeln(row);
      }
      final csvBytes = utf8.encode(csvBuffer.toString());
      await csvFile.writeAsBytes(csvBytes, flush: true);

      // 2. Build Compact Enriched JSON v2 payload (top 8 relevant satellites per tick)
      final jsonPayload = {
        'schema_version': '2.2-raw-flight',
        'session_name': sessionTag,
        'start_time_utc': startTimeUtc.toIso8601String(),
        'end_time_utc': DateTime.now().toUtc().toIso8601String(),
        'sample_count': samples.length,
        'max_relevant_satellites_per_sample': 8,
        'columns_recorded': CorrelatedSample.csvHeaders,
        'samples': samples.map((s) => s.toJson()).toList(),
      };
      final jsonBytes = utf8.encode(jsonEncode(jsonPayload));
      await jsonFile.writeAsBytes(jsonBytes, flush: true);

      // 3. Pack CSV + JSON into a POSIX TAR stream and compress with native ZLib (level 6 for fast mobile response)
      final tarBytes = _buildTarArchive({
        csvFileName: Uint8List.fromList(csvBytes),
        jsonFileName: Uint8List.fromList(jsonBytes),
      });
      final gzipCodec = GZipCodec(level: 6);
      final compressedBytes = gzipCodec.encode(tarBytes);
      await tarGzFile.writeAsBytes(compressedBytes, flush: true);

      lastRawBytes = csvBytes.length + jsonBytes.length;
      lastCompressedBytes = compressedBytes.length;
      lastExportedCsvPath = csvFile.path;
      lastExportedJsonPath = jsonFile.path;
      lastExportedTarGzPath = tarGzFile.path;

      return tarGzFile.path;
    } catch (_) {
      return null;
    }
  }

  /// Opens the native Android share sheet with the compressed `.tar.gz` archive.
  /// If an export is currently finalizing, waits for it to finish before sharing!
  Future<bool> shareLastSessionFiles() async {
    if (_ongoingExportFuture != null) {
      await _ongoingExportFuture;
    } else if (_isRecording && _samples.isNotEmpty) {
      await stopAndExportCompressed();
    }

    if (lastExportedTarGzPath != null && File(lastExportedTarGzPath!).existsSync()) {
      final ratio = lastRawBytes > 0
          ? ((1.0 - lastCompressedBytes / lastRawBytes) * 100.0).toStringAsFixed(0)
          : '0';
      final kb = (lastCompressedBytes / 1024.0).toStringAsFixed(1);
      await Share.shareXFiles(
        [XFile(lastExportedTarGzPath!, mimeType: 'application/gzip')],
        subject: 'SatCom Flight Raw Telemetry ($_sessionTag)',
        text: 'Archive brute de vol SatCom compressée ($kb Ko, -$ratio% — contient CSV 78 colonnes + JSON Top 8 satellites).',
      );
      return true;
    }
    return false;
  }

  static Uint8List _buildTarArchive(Map<String, Uint8List> files) {
    final builder = BytesBuilder(copy: false);
    final mtimeOctal = (DateTime.now().millisecondsSinceEpoch ~/ 1000)
        .toRadixString(8)
        .padLeft(11, '0');

    for (final entry in files.entries) {
      final header = Uint8List(512);
      _writeAscii(header, 0, entry.key, 100);
      _writeAscii(header, 100, '0000644\x00', 8);
      _writeAscii(header, 108, '0000000\x00', 8);
      _writeAscii(header, 116, '0000000\x00', 8);
      final sizeOctal = entry.value.length.toRadixString(8).padLeft(11, '0');
      _writeAscii(header, 124, '$sizeOctal\x00', 12);
      _writeAscii(header, 136, '$mtimeOctal\x00', 12);
      for (int i = 148; i < 156; i++) {
        header[i] = 0x20;
      }
      header[156] = 0x30;
      _writeAscii(header, 257, 'ustar\x00', 6);
      _writeAscii(header, 263, '00', 2);

      int chksum = 0;
      for (int i = 0; i < 512; i++) {
        chksum += header[i];
      }
      final chkOctal = chksum.toRadixString(8).padLeft(6, '0');
      _writeAscii(header, 148, '$chkOctal\x00 ', 8);

      builder.add(header);
      builder.add(entry.value);

      final rem = entry.value.length % 512;
      if (rem != 0) {
        builder.add(Uint8List(512 - rem));
      }
    }

    builder.add(Uint8List(1024));
    return builder.takeBytes();
  }

  static void _writeAscii(Uint8List buf, int offset, String s, int maxLen) {
    final bytes = ascii.encode(s);
    final n = bytes.length < maxLen ? bytes.length : maxLen;
    for (int i = 0; i < n; i++) {
      buf[offset + i] = bytes[i];
    }
  }

  static String _formatTimestamp(DateTime dt) {
    String two(int n) => n.toString().padLeft(2, '0');
    return '${dt.year}${two(dt.month)}${two(dt.day)}_${two(dt.hour)}${two(dt.minute)}${two(dt.second)}';
  }
}
