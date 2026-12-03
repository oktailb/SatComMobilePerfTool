import 'package:flutter_test/flutter_test.dart';
import 'package:satcom_mobile_perf/data/services/flight_sensors_service.dart';
import 'package:satcom_mobile_perf/data/services/sgp4_orbital_service.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';
import 'package:satcom_mobile_perf/domain/models/network_metric.dart';
import 'package:satcom_mobile_perf/domain/models/session_models.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('SGP4 Orbital Engine computes visible satellites, ECEF, distances, Doppler & footprints', () async {
    final service = Sgp4OrbitalService();
    final count = await service.loadConstellation('Starlink');
    expect(count, greaterThan(0));

    final res = service.computeSkyAndFootprints(
      lat: 43.4367,
      lon: 5.2150,
      altM: 30.0,
      headingDeg: 90.0,
      pitchDeg: 5.0,
      rollDeg: -10.0,
      minElevationDeg: 5.0,
    );

    expect(res.footprints, isNotEmpty);
    expect(res.visibleSatellites.length, lessThanOrEqualTo(Sgp4OrbitalService.maxRelevantSatellites));
    if (res.visibleSatellites.isNotEmpty) {
      final top = res.visibleSatellites.first;
      expect(top.distanceKm, greaterThan(200.0));
      expect(top.orbitalAltKm, greaterThan(200.0));
      expect(top.freeSpacePathLossDb, greaterThan(100.0));
      expect(top.propagationDelayMs, greaterThan(0.5));
      expect(top.relAzimuthDeg, inInclusiveRange(0.0, 360.0));
    }
  });

  test('3D ENU Attitude solver gives accurate Heading/Pitch/Roll in both Upright (Debout) and Flat (À plat) modes', () {
    // 1. UPRIGHT mode (screen facing pilot, back -Z pointing North, +Y pointing Up, +X pointing East)
    // Gravity reaction = (0, +9.81, 0), Magnetic North = (0, -30, -25) (North along -Z, dipping down -Y)
    final uprightNorth = FlightSensorsService.computeAttitudeFromVectors(
      ax: 0.0, ay: 9.81, az: 0.0,
      mx: 0.0, my: -30.0, mz: -25.0,
      orientation: PhoneMountOrientation.upright,
    );
    expect(uprightNorth.$1, closeTo(0.0, 0.5));  // Heading = 0° (North)
    expect(uprightNorth.$2, closeTo(0.0, 0.5));  // Pitch = 0°
    expect(uprightNorth.$3, closeTo(0.0, 0.5));  // Roll = 0°

    // Turn 90° clockwise (East): Back -Z now points East, so North is to the LEFT (-X)
    final uprightEast = FlightSensorsService.computeAttitudeFromVectors(
      ax: 0.0, ay: 9.81, az: 0.0,
      mx: -25.0, my: -30.0, mz: 0.0,
      orientation: PhoneMountOrientation.upright,
    );
    expect(uprightEast.$1, closeTo(90.0, 0.5));  // Heading = 90° (East)

    // 2. FLAT mode (screen facing Up, top +Y pointing North, +Z pointing Up, +X pointing East)
    final flatNorth = FlightSensorsService.computeAttitudeFromVectors(
      ax: 0.0, ay: 0.0, az: 9.81,
      mx: 0.0, my: 25.0, mz: -30.0,
      orientation: PhoneMountOrientation.flat,
    );
    expect(flatNorth.$1, closeTo(0.0, 0.5));     // Heading = 0° (North)
    expect(flatNorth.$2, closeTo(0.0, 0.5));     // Pitch = 0°
    expect(flatNorth.$3, closeTo(0.0, 0.5));     // Roll = 0°

    // Turn 90° clockwise (East): Top +Y points East, so North is to the LEFT (-X)
    final flatEast = FlightSensorsService.computeAttitudeFromVectors(
      ax: 0.0, ay: 0.0, az: 9.81,
      mx: -25.0, my: 0.0, mz: -30.0,
      orientation: PhoneMountOrientation.flat,
    );
    expect(flatEast.$1, closeTo(90.0, 0.5));     // Heading = 90° (East)
  });

  test('BandwidthPreset covers 10K (10 Kbps) to 10G (10,000,000 Kbps) typical presets', () {
    expect(BandwidthPreset.typicalPresets.first.id, equals('10K'));
    expect(BandwidthPreset.typicalPresets.first.kbps, equals(10.0));
    expect(BandwidthPreset.typicalPresets.last.id, equals('10G'));
    expect(BandwidthPreset.typicalPresets.last.kbps, equals(10000000.0));
  });

  test('PhaseRadarMemory stores multi-axis Heading, Pitch and Roll performance bins across 4 modes', () {
    final udpDlMem = PhaseRadarMemory(TestPhaseMode.udpDownload);
    final tcpUlMem = PhaseRadarMemory(TestPhaseMode.tcpUpload);

    udpDlMem.addSample(
      headingDeg: 15.0,
      relAzimuthDeg: 25.0,
      pitchDeg: 12.0,
      rollDeg: -22.0,
      throughputMbps: 88.5,
      rttMs: 28.0,
      lossPct: 0.2,
    );
    udpDlMem.isCompleted = true;

    tcpUlMem.addSample(
      headingDeg: 180.0,
      relAzimuthDeg: 180.0,
      pitchDeg: -10.0,
      rollDeg: 15.0,
      throughputMbps: 42.0,
      rttMs: 35.0,
      lossPct: 1.5,
    );

    expect(udpDlMem.hasData, isTrue);
    expect(udpDlMem.isCompleted, isTrue);
    expect(udpDlMem.headingBins[1].avgMbps, closeTo(88.5, 0.01));
    expect(tcpUlMem.headingBins[18].avgMbps, closeTo(42.0, 0.01));

    final json = udpDlMem.toJson();
    expect(json['mode'], equals('UDP_DOWN'));
    expect((json['by_heading_10deg'] as Map).isNotEmpty, isTrue);
    expect((json['by_pitch_5deg'] as Map).isNotEmpty, isTrue);
    expect((json['by_roll_5deg'] as Map).isNotEmpty, isTrue);
  });

  test('CorrelatedSample includes full positional, angular, ECEF, RF and aircraft telemetry fields', () {
    final att = AttitudeState(
      timestamp: DateTime.now(),
      lat: 34.6328,
      lon: 135.2289,
      altM: 120.0,
      headingDeg: 180.0,
      pitchDeg: 4.5,
      rollDeg: -12.0,
      groundSpeedKmh: 185.0,
      gpsTrackDeg: 174.0,
      yawRateDps: 3.2,
      gLoadNormal: 1.15,
    );
    final net = LiveNetworkMetric(
      timestamp: DateTime.now(),
      mode: TestPhaseMode.tcpDownload,
      testType: 'TCP_DOWN',
      throughputMbps: 112.4,
      rttMs: 29.5,
      jitterMs: 2.1,
      packetLossPct: 0.0,
      retransmissions: 1,
    );

    final sample = CorrelatedSample.fromLive(
      att: att,
      constellation: 'OneWeb',
      primarySat: null,
      allSats: const [],
      net: net,
    );

    final json = sample.toJson();
    expect(json['constellation'], equals('OneWeb'));
    expect(json['heli_crab_angle_deg'], closeTo(6.0, 0.1));
    expect(json['throughput_kbps'], closeTo(112400.0, 0.1));
    expect(json.containsKey('sat_distance_km'), isTrue);
    expect(json.containsKey('sat_orbital_alt_km'), isTrue);
    expect(json.containsKey('sat_ecef_x_km'), isTrue);
    expect(json.containsKey('sat_doppler_shift_hz'), isTrue);
    expect(json.containsKey('sat_propagation_delay_ms'), isTrue);
    expect(json.containsKey('sat_fspl_db'), isTrue);
    expect(sample.toCsvRow().length, equals(CorrelatedSample.csvHeaders.length));
  });
}
