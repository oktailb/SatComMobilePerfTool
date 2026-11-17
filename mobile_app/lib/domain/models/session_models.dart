import 'package:satcom_mobile_perf/data/services/sgp4_orbital_service.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';
import 'package:satcom_mobile_perf/domain/models/network_metric.dart';

/// Comprehensive raw flight-test sample correlating:
/// 1. Full Helicopter GPS & 3D IMU Attitude + Angular Rates + G-Load + Tare + Crab Angle
/// 2. Full Constellation & Satellite Positional/Angular/Kinematic/RF Geometry (Primary + Backup Sats + All Visible Sats)
/// 3. Instantaneous Network Performance Metrics (Kbps, Mbps, RTT, Jitter, Loss, Retransmissions)
///
/// Designed for raw in-flight recording ("black-box" philosophy) and thorough post-flight PC analysis.
class CorrelatedSample {
  final int timestampMs;
  final String timeIso;

  // --- Aircraft Position, Velocity & 3D Attitude ---
  final double heliLat;
  final double heliLon;
  final double heliAltM;
  final double heliGpsAccuracyM;
  final double heliGroundSpeedKmh;
  final double heliGroundSpeedKts;
  final double heliVerticalSpeedMps;
  final double heliGpsTrackDeg;
  final double heliHeadingDeg;
  final double heliRawHeadingDeg;
  final double heliPitchDeg;
  final double heliRawPitchDeg;
  final double heliRollDeg;
  final double heliRawRollDeg;
  final double heliCrabAngleDeg;
  final double heliSignedDriftDeg;
  final double heliTotalTiltDeg;
  final double heliYawRateDps;
  final double heliPitchRateDps;
  final double heliRollRateDps;
  final double heliGLoad;
  final double tareHeadingOffsetDeg;
  final double tarePitchOffsetDeg;
  final double tareRollOffsetDeg;

  // --- Constellation Summary ---
  final String constellation;
  final int visibleSatCount;
  final int unmaskedSatCount;
  final int rotorZoneSatCount;

  // --- Primary Serving Satellite (#1 Highest Elevation) Full Geometry & RF ---
  final String satName;
  final int satNoradId;
  final double satSubLat;
  final double satSubLon;
  final double satOrbitalAltKm;
  final double satEcefXKm;
  final double satEcefYKm;
  final double satEcefZKm;
  final double satVelEcefXKmS;
  final double satVelEcefYKmS;
  final double satVelEcefZKmS;
  final double satAzimuthDeg;
  final double satElevationDeg;
  final double satDistanceKm;
  final double satCentralEarthAngleDeg;
  final double satRangeRateKmS;
  final double satDopplerShiftHz;
  final double satPropagationDelayMs;
  final double satFsplDb;
  final double satRelAzimuthDeg;
  final double satRelElevationDeg;
  final double antennaOffBoresightDeg;
  final bool isMasked;
  final bool inRotorZone;
  final String maskStatus;

  // --- Secondary Candidate Satellite (#2) for Handover Analysis ---
  final String sat2Name;
  final double sat2AzimuthDeg;
  final double sat2ElevationDeg;
  final double sat2DistanceKm;
  final double sat2RelAzimuthDeg;
  final double sat2RelElevationDeg;
  final bool sat2IsMasked;

  // --- Tertiary Candidate Satellite (#3) for Handover Analysis ---
  final String sat3Name;
  final double sat3AzimuthDeg;
  final double sat3ElevationDeg;
  final double sat3DistanceKm;
  final double sat3RelAzimuthDeg;
  final double sat3RelElevationDeg;
  final bool sat3IsMasked;

  // --- Network Benchmark Metrics ---
  final String testType;
  final String serverHost;
  final int serverPort;
  final String targetBwLabel;
  final double targetBwKbps;
  final double throughputKbps;
  final double throughputMbps;
  final double rttMs;
  final double jitterMs;
  final double packetLossPct;
  final int retransmissions;

  // --- Complete Array of All Visible Satellites (stored in JSON export) ---
  final List<SatellitePosition> allVisibleSatellites;

  const CorrelatedSample({
    required this.timestampMs,
    required this.timeIso,
    required this.heliLat,
    required this.heliLon,
    required this.heliAltM,
    required this.heliGpsAccuracyM,
    required this.heliGroundSpeedKmh,
    required this.heliGroundSpeedKts,
    required this.heliVerticalSpeedMps,
    required this.heliGpsTrackDeg,
    required this.heliHeadingDeg,
    required this.heliRawHeadingDeg,
    required this.heliPitchDeg,
    required this.heliRawPitchDeg,
    required this.heliRollDeg,
    required this.heliRawRollDeg,
    required this.heliCrabAngleDeg,
    required this.heliSignedDriftDeg,
    required this.heliTotalTiltDeg,
    required this.heliYawRateDps,
    required this.heliPitchRateDps,
    required this.heliRollRateDps,
    required this.heliGLoad,
    required this.tareHeadingOffsetDeg,
    required this.tarePitchOffsetDeg,
    required this.tareRollOffsetDeg,
    required this.constellation,
    required this.visibleSatCount,
    required this.unmaskedSatCount,
    required this.rotorZoneSatCount,
    required this.satName,
    required this.satNoradId,
    required this.satSubLat,
    required this.satSubLon,
    required this.satOrbitalAltKm,
    required this.satEcefXKm,
    required this.satEcefYKm,
    required this.satEcefZKm,
    required this.satVelEcefXKmS,
    required this.satVelEcefYKmS,
    required this.satVelEcefZKmS,
    required this.satAzimuthDeg,
    required this.satElevationDeg,
    required this.satDistanceKm,
    required this.satCentralEarthAngleDeg,
    required this.satRangeRateKmS,
    required this.satDopplerShiftHz,
    required this.satPropagationDelayMs,
    required this.satFsplDb,
    required this.satRelAzimuthDeg,
    required this.satRelElevationDeg,
    required this.antennaOffBoresightDeg,
    required this.isMasked,
    required this.inRotorZone,
    required this.maskStatus,
    required this.sat2Name,
    required this.sat2AzimuthDeg,
    required this.sat2ElevationDeg,
    required this.sat2DistanceKm,
    required this.sat2RelAzimuthDeg,
    required this.sat2RelElevationDeg,
    required this.sat2IsMasked,
    required this.sat3Name,
    required this.sat3AzimuthDeg,
    required this.sat3ElevationDeg,
    required this.sat3DistanceKm,
    required this.sat3RelAzimuthDeg,
    required this.sat3RelElevationDeg,
    required this.sat3IsMasked,
    required this.testType,
    required this.serverHost,
    required this.serverPort,
    required this.targetBwLabel,
    required this.targetBwKbps,
    required this.throughputKbps,
    required this.throughputMbps,
    required this.rttMs,
    required this.jitterMs,
    required this.packetLossPct,
    required this.retransmissions,
    required this.allVisibleSatellites,
  });

  factory CorrelatedSample.fromLive({
    required AttitudeState att,
    required String constellation,
    required SatellitePosition? primarySat,
    required List<SatellitePosition> allSats,
    required LiveNetworkMetric net,
  }) {
    final p = primarySat ?? (allSats.isNotEmpty ? allSats.first : null);
    final s2 = allSats.length > 1 ? allSats[1] : null;
    final s3 = allSats.length > 2 ? allSats[2] : null;

    final unmaskedCount = allSats.where((s) => !s.isMasked).length;
    final rotorCount = allSats.where((s) => s.inRotorZone).length;

    return CorrelatedSample(
      timestampMs: att.timestamp.millisecondsSinceEpoch,
      timeIso: att.timestamp.toUtc().toIso8601String(),
      heliLat: att.lat,
      heliLon: att.lon,
      heliAltM: att.altM,
      heliGpsAccuracyM: att.gpsAccuracyM,
      heliGroundSpeedKmh: att.groundSpeedKmh,
      heliGroundSpeedKts: double.parse(att.groundSpeedKts.toStringAsFixed(2)),
      heliVerticalSpeedMps: att.verticalSpeedMps,
      heliGpsTrackDeg: att.gpsTrackDeg,
      heliHeadingDeg: att.headingDeg,
      heliRawHeadingDeg: att.rawHeadingDeg,
      heliPitchDeg: att.pitchDeg,
      heliRawPitchDeg: att.rawPitchDeg,
      heliRollDeg: att.rollDeg,
      heliRawRollDeg: att.rawRollDeg,
      heliCrabAngleDeg: double.parse(att.crabAngleDeg.toStringAsFixed(2)),
      heliSignedDriftDeg: double.parse(att.signedDriftAngleDeg.toStringAsFixed(2)),
      heliTotalTiltDeg: double.parse(att.totalTiltDeg.toStringAsFixed(2)),
      heliYawRateDps: att.yawRateDps,
      heliPitchRateDps: att.pitchRateDps,
      heliRollRateDps: att.rollRateDps,
      heliGLoad: att.gLoadNormal,
      tareHeadingOffsetDeg: att.tareHeadingOffsetDeg,
      tarePitchOffsetDeg: att.tarePitchOffsetDeg,
      tareRollOffsetDeg: att.tareRollOffsetDeg,
      constellation: constellation,
      visibleSatCount: allSats.length,
      unmaskedSatCount: unmaskedCount,
      rotorZoneSatCount: rotorCount,
      satName: p?.name ?? 'N/A',
      satNoradId: p?.noradId ?? 0,
      satSubLat: p?.subLat ?? 0.0,
      satSubLon: p?.subLon ?? 0.0,
      satOrbitalAltKm: p?.orbitalAltKm ?? 0.0,
      satEcefXKm: p?.ecefXKm ?? 0.0,
      satEcefYKm: p?.ecefYKm ?? 0.0,
      satEcefZKm: p?.ecefZKm ?? 0.0,
      satVelEcefXKmS: p?.velEcefXKmS ?? 0.0,
      satVelEcefYKmS: p?.velEcefYKmS ?? 0.0,
      satVelEcefZKmS: p?.velEcefZKmS ?? 0.0,
      satAzimuthDeg: p?.azimuthDeg ?? 0.0,
      satElevationDeg: p?.elevationDeg ?? 0.0,
      satDistanceKm: p?.distanceKm ?? 0.0,
      satCentralEarthAngleDeg: p?.centralEarthAngleDeg ?? 0.0,
      satRangeRateKmS: p?.rangeRateKmPerS ?? 0.0,
      satDopplerShiftHz: p?.dopplerShiftHz ?? 0.0,
      satPropagationDelayMs: p?.propagationDelayMs ?? 0.0,
      satFsplDb: p?.freeSpacePathLossDb ?? 0.0,
      satRelAzimuthDeg: p?.relAzimuthDeg ?? 0.0,
      satRelElevationDeg: p?.relElevationDeg ?? 0.0,
      antennaOffBoresightDeg: p?.offBoresightDeg ?? 0.0,
      isMasked: p?.isMasked ?? false,
      inRotorZone: p?.inRotorZone ?? false,
      maskStatus: p?.maskStatus ?? 'N/A',
      sat2Name: s2?.name ?? 'N/A',
      sat2AzimuthDeg: s2?.azimuthDeg ?? 0.0,
      sat2ElevationDeg: s2?.elevationDeg ?? 0.0,
      sat2DistanceKm: s2?.distanceKm ?? 0.0,
      sat2RelAzimuthDeg: s2?.relAzimuthDeg ?? 0.0,
      sat2RelElevationDeg: s2?.relElevationDeg ?? 0.0,
      sat2IsMasked: s2?.isMasked ?? false,
      sat3Name: s3?.name ?? 'N/A',
      sat3AzimuthDeg: s3?.azimuthDeg ?? 0.0,
      sat3ElevationDeg: s3?.elevationDeg ?? 0.0,
      sat3DistanceKm: s3?.distanceKm ?? 0.0,
      sat3RelAzimuthDeg: s3?.relAzimuthDeg ?? 0.0,
      sat3RelElevationDeg: s3?.relElevationDeg ?? 0.0,
      sat3IsMasked: s3?.isMasked ?? false,
      testType: net.testType,
      serverHost: net.serverHost,
      serverPort: net.serverPort,
      targetBwLabel: net.targetBwLabel,
      targetBwKbps: net.targetBwKbps,
      throughputKbps: net.throughputKbps,
      throughputMbps: net.throughputMbps,
      rttMs: net.rttMs,
      jitterMs: net.jitterMs,
      packetLossPct: net.packetLossPct,
      retransmissions: net.retransmissions,
      allVisibleSatellites: allSats,
    );
  }

  static const List<String> csvHeaders = [
    'timestamp_ms',
    'time_iso',
    'heli_lat',
    'heli_lon',
    'heli_alt_m',
    'heli_gps_accuracy_m',
    'heli_ground_speed_kmh',
    'heli_ground_speed_kts',
    'heli_vertical_speed_mps',
    'heli_gps_track_deg',
    'heli_heading_deg',
    'heli_raw_heading_deg',
    'heli_pitch_deg',
    'heli_raw_pitch_deg',
    'heli_roll_deg',
    'heli_raw_roll_deg',
    'heli_crab_angle_deg',
    'heli_signed_drift_deg',
    'heli_total_tilt_deg',
    'heli_yaw_rate_dps',
    'heli_pitch_rate_dps',
    'heli_roll_rate_dps',
    'heli_g_load',
    'tare_heading_offset_deg',
    'tare_pitch_offset_deg',
    'tare_roll_offset_deg',
    'constellation',
    'visible_sat_count',
    'unmasked_sat_count',
    'rotor_zone_sat_count',
    'sat_name',
    'sat_norad_id',
    'sat_sub_lat',
    'sat_sub_lon',
    'sat_orbital_alt_km',
    'sat_ecef_x_km',
    'sat_ecef_y_km',
    'sat_ecef_z_km',
    'sat_vel_ecef_x_kms',
    'sat_vel_ecef_y_kms',
    'sat_vel_ecef_z_kms',
    'sat_azimuth_deg',
    'sat_elevation_deg',
    'sat_distance_km',
    'sat_central_earth_angle_deg',
    'sat_range_rate_km_s',
    'sat_doppler_shift_hz',
    'sat_propagation_delay_ms',
    'sat_fspl_db',
    'sat_rel_azimuth_deg',
    'sat_rel_elevation_deg',
    'antenna_off_boresight_deg',
    'is_masked',
    'in_rotor_zone',
    'mask_status',
    'sat2_name',
    'sat2_azimuth_deg',
    'sat2_elevation_deg',
    'sat2_distance_km',
    'sat2_rel_azimuth_deg',
    'sat2_rel_elevation_deg',
    'sat2_is_masked',
    'sat3_name',
    'sat3_azimuth_deg',
    'sat3_elevation_deg',
    'sat3_distance_km',
    'sat3_rel_azimuth_deg',
    'sat3_rel_elevation_deg',
    'sat3_is_masked',
    'test_type',
    'server_host',
    'server_port',
    'target_bw_label',
    'target_bw_kbps',
    'throughput_kbps',
    'throughput_mbps',
    'rtt_ms',
    'jitter_ms',
    'packet_loss_pct',
    'retransmissions',
  ];

  List<dynamic> toCsvRow() => [
        timestampMs,
        timeIso,
        heliLat,
        heliLon,
        heliAltM,
        heliGpsAccuracyM,
        heliGroundSpeedKmh,
        heliGroundSpeedKts,
        heliVerticalSpeedMps,
        heliGpsTrackDeg,
        heliHeadingDeg,
        heliRawHeadingDeg,
        heliPitchDeg,
        heliRawPitchDeg,
        heliRollDeg,
        heliRawRollDeg,
        heliCrabAngleDeg,
        heliSignedDriftDeg,
        heliTotalTiltDeg,
        heliYawRateDps,
        heliPitchRateDps,
        heliRollRateDps,
        heliGLoad,
        tareHeadingOffsetDeg,
        tarePitchOffsetDeg,
        tareRollOffsetDeg,
        constellation,
        visibleSatCount,
        unmaskedSatCount,
        rotorZoneSatCount,
        satName,
        satNoradId,
        satSubLat,
        satSubLon,
        satOrbitalAltKm,
        satEcefXKm,
        satEcefYKm,
        satEcefZKm,
        satVelEcefXKmS,
        satVelEcefYKmS,
        satVelEcefZKmS,
        satAzimuthDeg,
        satElevationDeg,
        satDistanceKm,
        satCentralEarthAngleDeg,
        satRangeRateKmS,
        satDopplerShiftHz,
        satPropagationDelayMs,
        satFsplDb,
        satRelAzimuthDeg,
        satRelElevationDeg,
        antennaOffBoresightDeg,
        isMasked,
        inRotorZone,
        maskStatus,
        sat2Name,
        sat2AzimuthDeg,
        sat2ElevationDeg,
        sat2DistanceKm,
        sat2RelAzimuthDeg,
        sat2RelElevationDeg,
        sat2IsMasked,
        sat3Name,
        sat3AzimuthDeg,
        sat3ElevationDeg,
        sat3DistanceKm,
        sat3RelAzimuthDeg,
        sat3RelElevationDeg,
        sat3IsMasked,
        testType,
        serverHost,
        serverPort,
        targetBwLabel,
        targetBwKbps,
        throughputKbps,
        throughputMbps,
        rttMs,
        jitterMs,
        packetLossPct,
        retransmissions,
      ];

  Map<String, dynamic> toJson() => {
        'timestamp_ms': timestampMs,
        'time_iso': timeIso,
        'heli_lat': heliLat,
        'heli_lon': heliLon,
        'heli_alt_m': heliAltM,
        'heli_gps_accuracy_m': heliGpsAccuracyM,
        'heli_ground_speed_kmh': heliGroundSpeedKmh,
        'heli_ground_speed_kts': heliGroundSpeedKts,
        'heli_vertical_speed_mps': heliVerticalSpeedMps,
        'heli_gps_track_deg': heliGpsTrackDeg,
        'heli_heading_deg': heliHeadingDeg,
        'heli_raw_heading_deg': heliRawHeadingDeg,
        'heli_pitch_deg': heliPitchDeg,
        'heli_raw_pitch_deg': heliRawPitchDeg,
        'heli_roll_deg': heliRollDeg,
        'heli_raw_roll_deg': heliRawRollDeg,
        'heli_crab_angle_deg': heliCrabAngleDeg,
        'heli_signed_drift_deg': heliSignedDriftDeg,
        'heli_total_tilt_deg': heliTotalTiltDeg,
        'heli_yaw_rate_dps': heliYawRateDps,
        'heli_pitch_rate_dps': heliPitchRateDps,
        'heli_roll_rate_dps': heliRollRateDps,
        'heli_g_load': heliGLoad,
        'tare_heading_offset_deg': tareHeadingOffsetDeg,
        'tare_pitch_offset_deg': tarePitchOffsetDeg,
        'tare_roll_offset_deg': tareRollOffsetDeg,
        'constellation': constellation,
        'visible_sat_count': visibleSatCount,
        'unmasked_sat_count': unmaskedSatCount,
        'rotor_zone_sat_count': rotorZoneSatCount,
        'sat_name': satName,
        'sat_norad_id': satNoradId,
        'sat_sub_lat': satSubLat,
        'sat_sub_lon': satSubLon,
        'sat_orbital_alt_km': satOrbitalAltKm,
        'sat_ecef_x_km': satEcefXKm,
        'sat_ecef_y_km': satEcefYKm,
        'sat_ecef_z_km': satEcefZKm,
        'sat_vel_ecef_x_kms': satVelEcefXKmS,
        'sat_vel_ecef_y_kms': satVelEcefYKmS,
        'sat_vel_ecef_z_kms': satVelEcefZKmS,
        'sat_azimuth_deg': satAzimuthDeg,
        'sat_elevation_deg': satElevationDeg,
        'sat_distance_km': satDistanceKm,
        'sat_central_earth_angle_deg': satCentralEarthAngleDeg,
        'sat_range_rate_km_s': satRangeRateKmS,
        'sat_doppler_shift_hz': satDopplerShiftHz,
        'sat_propagation_delay_ms': satPropagationDelayMs,
        'sat_fspl_db': satFsplDb,
        'sat_rel_azimuth_deg': satRelAzimuthDeg,
        'sat_rel_elevation_deg': satRelElevationDeg,
        'antenna_off_boresight_deg': antennaOffBoresightDeg,
        'is_masked': isMasked,
        'in_rotor_zone': inRotorZone,
        'mask_status': maskStatus,
        'sat2_name': sat2Name,
        'sat2_azimuth_deg': sat2AzimuthDeg,
        'sat2_elevation_deg': sat2ElevationDeg,
        'sat2_distance_km': sat2DistanceKm,
        'sat2_rel_azimuth_deg': sat2RelAzimuthDeg,
        'sat2_rel_elevation_deg': sat2RelElevationDeg,
        'sat2_is_masked': sat2IsMasked,
        'sat3_name': sat3Name,
        'sat3_azimuth_deg': sat3AzimuthDeg,
        'sat3_elevation_deg': sat3ElevationDeg,
        'sat3_distance_km': sat3DistanceKm,
        'sat3_rel_azimuth_deg': sat3RelAzimuthDeg,
        'sat3_rel_elevation_deg': sat3RelElevationDeg,
        'sat3_is_masked': sat3IsMasked,
        'test_type': testType,
        'server_host': serverHost,
        'server_port': serverPort,
        'target_bw_label': targetBwLabel,
        'target_bw_kbps': targetBwKbps,
        'throughput_kbps': throughputKbps,
        'throughput_mbps': throughputMbps,
        'rtt_ms': rttMs,
        'jitter_ms': jitterMs,
        'packet_loss_pct': packetLossPct,
        'retransmissions': retransmissions,
        'all_visible_satellites': allVisibleSatellites.map((s) => s.toJson()).toList(),
      };
}

/// Angular performance bin accumulator (retained in domain models for JSON summary export
/// and unit test compatibility; excluded from mobile cockpit UI).
class AngularBinStat {
  int count = 0;
  double sumMbps = 0.0;
  double sumRttMs = 0.0;
  double sumLossPct = 0.0;

  double get avgMbps => count > 0 ? sumMbps / count : 0.0;
  double get avgKbps => avgMbps * 1000.0;
  double get avgRttMs => count > 0 ? sumRttMs / count : 0.0;
  double get avgLossPct => count > 0 ? sumLossPct / count : 0.0;

  void add(double mbps, double rtt, double loss) {
    count++;
    sumMbps += mbps;
    sumRttMs += rtt;
    sumLossPct += loss;
  }

  Map<String, dynamic> toJson() => {
        'count': count,
        'avg_kbps': double.parse(avgKbps.toStringAsFixed(2)),
        'avg_mbps': double.parse(avgMbps.toStringAsFixed(2)),
        'avg_rtt_ms': double.parse(avgRttMs.toStringAsFixed(2)),
        'avg_loss_pct': double.parse(avgLossPct.toStringAsFixed(2)),
      };
}

class PhaseRadarMemory {
  final TestPhaseMode mode;
  bool isCompleted = false;
  final List<AngularBinStat> headingBins = List.generate(36, (_) => AngularBinStat());
  final List<AngularBinStat> relAzBins = List.generate(36, (_) => AngularBinStat());
  final Map<String, AngularBinStat> pitchBins = {};
  final Map<String, AngularBinStat> rollBins = {};

  PhaseRadarMemory(this.mode);

  bool get hasData => headingBins.any((b) => b.count > 0);

  void addSample({
    required double headingDeg,
    required double relAzimuthDeg,
    required double pitchDeg,
    required double rollDeg,
    required double throughputMbps,
    required double rttMs,
    required double lossPct,
  }) {
    final hIdx = (((headingDeg % 360.0) + 360.0) % 360.0 ~/ 10).clamp(0, 35);
    headingBins[hIdx].add(throughputMbps, rttMs, lossPct);

    final relIdx = (((relAzimuthDeg % 360.0) + 360.0) % 360.0 ~/ 10).clamp(0, 35);
    relAzBins[relIdx].add(throughputMbps, rttMs, lossPct);

    final pBase = (pitchDeg / 5.0).floor() * 5;
    final pKey = '${pBase}_to_${pBase + 5}';
    pitchBins.putIfAbsent(pKey, () => AngularBinStat()).add(throughputMbps, rttMs, lossPct);

    final rBase = (rollDeg / 5.0).floor() * 5;
    final rKey = '${rBase}_to_${rBase + 5}';
    rollBins.putIfAbsent(rKey, () => AngularBinStat()).add(throughputMbps, rttMs, lossPct);
  }

  Map<String, dynamic> toJson() {
    final hMap = <String, dynamic>{};
    for (int i = 0; i < 36; i++) {
      if (headingBins[i].count > 0) {
        hMap['${i * 10}_${(i + 1) * 10}'] = headingBins[i].toJson();
      }
    }
    return {
      'mode': mode.code,
      'is_completed': isCompleted,
      'by_heading_10deg': hMap,
      'by_pitch_5deg': pitchBins.map((k, v) => MapEntry(k, v.toJson())),
      'by_roll_5deg': rollBins.map((k, v) => MapEntry(k, v.toJson())),
    };
  }
}

