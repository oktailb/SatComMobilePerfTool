import 'dart:convert';
import 'dart:io';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';

/// Raw Flight Telemetry Recorder ("Black-Box" Philosophy).
/// Passively records every available aircraft attitude, GPS, orbital satellite
/// positional/angular/RF, and network metric at each tick into CSV and JSON files
/// for post-flight analysis on PC.
class RawFlightRecorderService {
  final List<CorrelatedSample> _samples = [];
  bool _isRecording = false;
  DateTime? _sessionStartTime;
  String _sessionTag = 'Flight_Raw_Bench';
  String? lastExportedCsvPath;
  String? lastExportedJsonPath;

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

  /// Stops recording and writes both the full CSV and enriched JSON files.
  /// Returns the path of the generated CSV file (or null if no samples).
  Future<(String?, String?)> stopAndExport() async {
    _isRecording = false;
    if (_samples.isEmpty) return (null, null);

    try {
      final dir = await getApplicationDocumentsDirectory();
      final ts = _formatTimestamp(_sessionStartTime ?? DateTime.now().toUtc());
      final baseName = '${_sessionTag}_$ts';

      final csvFile = File('${dir.path}/$baseName.csv');
      final jsonFile = File('${dir.path}/$baseName.json');

      // 1. Write CSV with all 78 positional, angular, kinematic, RF & network columns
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
      await csvFile.writeAsString(csvBuffer.toString(), flush: true);

      // 2. Write Enriched JSON v2 (includes full `all_visible_satellites` array at each tick)
      final jsonPayload = {
        'schema_version': '2.1-raw-flight',
        'session_name': _sessionTag,
        'start_time_utc': _sessionStartTime?.toIso8601String(),
        'end_time_utc': DateTime.now().toUtc().toIso8601String(),
        'sample_count': _samples.length,
        'columns_recorded': CorrelatedSample.csvHeaders,
        'samples': _samples.map((s) => s.toJson()).toList(),
      };
      final jsonString = const JsonEncoder.withIndent('  ').convert(jsonPayload);
      await jsonFile.writeAsString(jsonString, flush: true);

      lastExportedCsvPath = csvFile.path;
      lastExportedJsonPath = jsonFile.path;
      return (csvFile.path, jsonFile.path);
    } catch (_) {
      return (null, null);
    }
  }

  /// Opens the native mobile share sheet to send the last recorded CSV + JSON files to PC.
  Future<bool> shareLastSessionFiles() async {
    final files = <XFile>[];
    if (lastExportedCsvPath != null && File(lastExportedCsvPath!).existsSync()) {
      files.add(XFile(lastExportedCsvPath!));
    }
    if (lastExportedJsonPath != null && File(lastExportedJsonPath!).existsSync()) {
      files.add(XFile(lastExportedJsonPath!));
    }
    if (files.isEmpty) return false;

    await Share.shareXFiles(
      files,
      subject: 'SatCom Flight Raw Telemetry ($_sessionTag)',
      text: 'Enregistrement brut de vol SatCom (CSV + JSON enrichi avec géométrie complète des satellites).',
    );
    return true;
  }

  static String _formatTimestamp(DateTime dt) {
    String two(int n) => n.toString().padLeft(2, '0');
    return '${dt.year}${two(dt.month)}${two(dt.day)}_${two(dt.hour)}${two(dt.minute)}${two(dt.second)}';
  }
}

