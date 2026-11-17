/// The 4 core network benchmark modes (plus idle state).
/// Running all 4 simultaneously is intentionally excluded to prevent
/// iperf3 single-slot lockouts, TCP ACK starvation, and UDP-over-TCP self-congestion.
enum TestPhaseMode {
  idle('IDLE', 'Idle', 'UDP', 'NONE'),
  udpDownload('UDP_DOWN', 'UDP Download', 'UDP', 'DOWNLOAD'),
  udpUpload('UDP_UP', 'UDP Upload', 'UDP', 'UPLOAD'),
  tcpDownload('TCP_DOWN', 'TCP Download', 'TCP', 'DOWNLOAD'),
  tcpUpload('TCP_UP', 'TCP Upload', 'TCP', 'UPLOAD');

  final String code;
  final String label;
  final String protocol;
  final String direction;

  const TestPhaseMode(this.code, this.label, this.protocol, this.direction);

  /// The 4 active benchmark modes (in standard sequential suite order).
  static const List<TestPhaseMode> activeModes = [
    TestPhaseMode.udpDownload,
    TestPhaseMode.udpUpload,
    TestPhaseMode.tcpDownload,
    TestPhaseMode.tcpUpload,
  ];
}

/// Typical bandwidth limit preset for the ComboBox (from 10 Kbps to 10 Gbps).
class BandwidthPreset {
  final String id;        // iperf-compatible string: "10K" .. "10G"
  final double kbps;      // Value in Kbps (10 to 10,000,000)
  final String displayLabel;
  final String category;

  const BandwidthPreset({
    required this.id,
    required this.kbps,
    required this.displayLabel,
    required this.category,
  });

  /// Complete list of typical SatCom & lab bandwidth limits from 10K to 10G.
  static const List<BandwidthPreset> typicalPresets = [
    // Narrowband / L-Band (Iridium Certus, SwiftBroadband)
    BandwidthPreset(id: '10K', kbps: 10, displayLabel: '10 Kbps (10K)', category: 'L-Band / Bas Débit'),
    BandwidthPreset(id: '25K', kbps: 25, displayLabel: '25 Kbps (25K)', category: 'L-Band / Bas Débit'),
    BandwidthPreset(id: '50K', kbps: 50, displayLabel: '50 Kbps (50K)', category: 'L-Band / Bas Débit'),
    BandwidthPreset(id: '100K', kbps: 100, displayLabel: '100 Kbps (100K)', category: 'L-Band / Bas Débit'),
    BandwidthPreset(id: '250K', kbps: 250, displayLabel: '250 Kbps (250K)', category: 'L-Band / Bas Débit'),
    BandwidthPreset(id: '500K', kbps: 500, displayLabel: '500 Kbps (500K)', category: 'L-Band / Bas Débit'),

    // Medium / Ku-Ka Band
    BandwidthPreset(id: '1M', kbps: 1000, displayLabel: '1 000 Kbps (1M)', category: 'Ku/Ka Moyen Débit'),
    BandwidthPreset(id: '2M', kbps: 2000, displayLabel: '2 000 Kbps (2M)', category: 'Ku/Ka Moyen Débit'),
    BandwidthPreset(id: '5M', kbps: 5000, displayLabel: '5 000 Kbps (5M)', category: 'Ku/Ka Moyen Débit'),
    BandwidthPreset(id: '10M', kbps: 10000, displayLabel: '10 000 Kbps (10M)', category: 'Ku/Ka Moyen Débit'),
    BandwidthPreset(id: '25M', kbps: 25000, displayLabel: '25 000 Kbps (25M)', category: 'Ku/Ka Moyen Débit'),
    BandwidthPreset(id: '50M', kbps: 50000, displayLabel: '50 000 Kbps (50M)', category: 'Ku/Ka Moyen Débit'),

    // LEO Broadband (Starlink Aviation, OneWeb)
    BandwidthPreset(id: '100M', kbps: 100000, displayLabel: '100 000 Kbps (100M)', category: 'LEO Haut Débit'),
    BandwidthPreset(id: '250M', kbps: 250000, displayLabel: '250 000 Kbps (250M)', category: 'LEO Haut Débit'),
    BandwidthPreset(id: '500M', kbps: 500000, displayLabel: '500 000 Kbps (500M)', category: 'LEO Haut Débit'),

    // Very High Capacity / Ground Test Bench
    BandwidthPreset(id: '1G', kbps: 1000000, displayLabel: '1 000 000 Kbps (1G)', category: 'Banc Sol / Très Haut Débit'),
    BandwidthPreset(id: '2.5G', kbps: 2500000, displayLabel: '2 500 000 Kbps (2.5G)', category: 'Banc Sol / Très Haut Débit'),
    BandwidthPreset(id: '5G', kbps: 5000000, displayLabel: '5 000 000 Kbps (5G)', category: 'Banc Sol / Très Haut Débit'),
    BandwidthPreset(id: '10G', kbps: 10000000, displayLabel: '10 000 000 Kbps (10G)', category: 'Banc Sol / Très Haut Débit'),
  ];

  static BandwidthPreset fromId(String id) {
    final norm = id.trim().toUpperCase();
    for (final p in typicalPresets) {
      if (p.id.toUpperCase() == norm) return p;
    }
    return typicalPresets[12]; // Default 100M (100,000 Kbps)
  }
}

/// Real-time network performance measurement snapshot.
class LiveNetworkMetric {
  final DateTime timestamp;
  final TestPhaseMode mode;
  final String testType;
  final double throughputKbps;
  final double throughputMbps;
  final double targetBwKbps;
  final String targetBwLabel;
  final double rttMs;
  final double jitterMs;
  final double packetLossPct;
  final int retransmissions;
  final String serverHost;
  final int serverPort;
  final String rawStatus;

  LiveNetworkMetric({
    required this.timestamp,
    this.mode = TestPhaseMode.idle,
    String? testType,
    double? throughputKbps,
    double? throughputMbps,
    this.targetBwKbps = 100000.0,
    this.targetBwLabel = '100M',
    this.rttMs = 0.0,
    this.jitterMs = 0.0,
    this.packetLossPct = 0.0,
    this.retransmissions = 0,
    this.serverHost = '89.187.160.1',
    this.serverPort = 5201,
    this.rawStatus = 'Ready',
  })  : testType = testType ?? mode.code,
        throughputKbps = throughputKbps ?? ((throughputMbps ?? 0.0) * 1000.0),
        throughputMbps = throughputMbps ?? ((throughputKbps ?? 0.0) / 1000.0);

  LiveNetworkMetric copyWith({
    DateTime? timestamp,
    TestPhaseMode? mode,
    String? testType,
    double? throughputKbps,
    double? throughputMbps,
    double? targetBwKbps,
    String? targetBwLabel,
    double? rttMs,
    double? jitterMs,
    double? packetLossPct,
    int? retransmissions,
    String? serverHost,
    int? serverPort,
    String? rawStatus,
  }) {
    return LiveNetworkMetric(
      timestamp: timestamp ?? this.timestamp,
      mode: mode ?? this.mode,
      testType: testType ?? this.testType,
      throughputKbps: throughputKbps ?? (throughputMbps != null ? throughputMbps * 1000.0 : this.throughputKbps),
      throughputMbps: throughputMbps ?? (throughputKbps != null ? throughputKbps / 1000.0 : this.throughputMbps),
      targetBwKbps: targetBwKbps ?? this.targetBwKbps,
      targetBwLabel: targetBwLabel ?? this.targetBwLabel,
      rttMs: rttMs ?? this.rttMs,
      jitterMs: jitterMs ?? this.jitterMs,
      packetLossPct: packetLossPct ?? this.packetLossPct,
      retransmissions: retransmissions ?? this.retransmissions,
      serverHost: serverHost ?? this.serverHost,
      serverPort: serverPort ?? this.serverPort,
      rawStatus: rawStatus ?? this.rawStatus,
    );
  }
}

