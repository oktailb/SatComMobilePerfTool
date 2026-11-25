import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';

/// Raw Flight Telemetry Recorder ("Black-Box" Philosophy).
/// Records every available aircraft attitude, GPS, orbital satellite
/// positional/angular/RF, and network metric at each tick, and compresses
/// the session (CSV + JSON) into a compact `.tar.gz` archive using Android/Dart's
/// native C-level `zlib` (`GZipCodec(level: 9)` — zero external dependencies).
class RawFlightRecorderService {
  final List<CorrelatedSample> _samples = [];
  bool _isRecording = false;
  DateTime? _sessionStartTime;
  String _sessionTag = 'Flight_Raw_Bench';

  String? lastExportedTarGzPath;
  String? lastExportedCsvPath;
  String? lastExportedJsonPath;
  int lastRawBytes = 0;
  int lastCompressedBytes = 0;

  bool get isRecording => _isRecording;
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

  /// Stops recording, writes the raw CSV and JSON files, and compresses both
  /// into a single high-ratio `.tar.gz` archive (GZip level 9) for sharing.
  Future<String?> stopAndExportCompressed() async {
    _isRecording = false;
    if (_samples.isEmpty) return null;

    try {
      final dir = await getApplicationDocumentsDirectory();
      final ts = _formatTimestamp(_sessionStartTime ?? DateTime.now().toUtc());
      final baseName = '${_sessionTag}_$ts';

      final csvFileName = '$baseName.csv';
      final jsonFileName = '$baseName.json';
      final tarGzFile = File('${dir.path}/$baseName.tar.gz');
      final csvFile = File('${dir.path}/$csvFileName');
      final jsonFile = File('${dir.path}/$jsonFileName');

      // 1. Build CSV payload (78 positional, angular, kinematic, RF & network columns)
      final csvBuffer = StringBuffer();
      csvBuffer.writeln(CorrelatedSample.csvHeaders.join(','));
      for (final s in _samples) {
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

      // 2. Build Enriched JSON v2 payload (includes full `all_visible_satellites` array)
      final jsonPayload = {
        'schema_version': '2.2-raw-flight',
        'session_name': _sessionTag,
        'start_time_utc': _sessionStartTime?.toIso8601String(),
        'end_time_utc': DateTime.now().toUtc().toIso8601String(),
        'sample_count': _samples.length,
        'columns_recorded': CorrelatedSample.csvHeaders,
        'samples': _samples.map((s) => s.toJson()).toList(),
      };
      final jsonBytes = utf8.encode(const JsonEncoder.withIndent('  ').convert(jsonPayload));
      await jsonFile.writeAsBytes(jsonBytes, flush: true);

      // 3. Pack both CSV and JSON into a standard POSIX TAR stream and compress
      //    with native Dart/Android ZLib at maximum compression level (level 9).
      final tarBytes = _buildTarArchive({
        csvFileName: Uint8List.fromList(csvBytes),
        jsonFileName: Uint8List.fromList(jsonBytes),
      });
      final gzipCodec = GZipCodec(level: ZLibOption.maxLevel);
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
  Future<bool> shareLastSessionFiles() async {
    if (lastExportedTarGzPath != null && File(lastExportedTarGzPath!).existsSync()) {
      final ratio = lastRawBytes > 0
          ? ((1.0 - lastCompressedBytes / lastRawBytes) * 100.0).toStringAsFixed(0)
          : '0';
      final kb = (lastCompressedBytes / 1024.0).toStringAsFixed(1);
      await Share.shareXFiles(
        [XFile(lastExportedTarGzPath!, mimeType: 'application/gzip')],
        subject: 'SatCom Flight Raw Telemetry ($_sessionTag)',
        text: 'Archive brute de vol SatCom compressée ($kb Ko, -$ratio% — contient CSV 78 colonnes + JSON complet).',
      );
      return true;
    }
    return false;
  }

  /// Builds a standard POSIX ustar `.tar` byte buffer in pure Dart (zero dependencies).
  static Uint8List _buildTarArchive(Map<String, Uint8List> files) {
    final builder = BytesBuilder(copy: false);
    final mtimeOctal = (DateTime.now().millisecondsSinceEpoch ~/ 1000)
        .toRadixString(8)
        .padLeft(11, '0');

    for (final entry in files.entries) {
      final header = Uint8List(512);
      _writeAscii(header, 0, entry.key, 100);
      _writeAscii(header, 100, '0000644\x00', 8); // File mode
      _writeAscii(header, 108, '0000000\x00', 8); // UID
      _writeAscii(header, 116, '0000000\x00', 8); // GID
      final sizeOctal = entry.value.length.toRadixString(8).padLeft(11, '0');
      _writeAscii(header, 124, '$sizeOctal\x00', 12);
      _writeAscii(header, 136, '$mtimeOctal\x00', 12);
      // Fill checksum field with spaces before computing
      for (int i = 148; i < 156; i++) {
        header[i] = 0x20;
      }
      header[156] = 0x30; // Typeflag '0' (regular file)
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

    // Two 512-byte zero blocks mark the end of a TAR archive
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
