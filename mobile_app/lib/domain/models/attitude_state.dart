import 'dart:math' as math;

/// Represents the instantaneous 3D attitude, position, and flight dynamics
/// of the helicopter measured by the mobile device's onboard GPS and IMU.
/// The pilot flies freely; the application passively records the state.
class AttitudeState {
  final DateTime timestamp;

  // Geodetic WGS-84 Position (GPS)
  final double lat;
  final double lon;
  final double altM;
  final double gpsAccuracyM;

  // Ground Velocity Vector (GPS)
  final double groundSpeedKmh;
  final double verticalSpeedMps;
  final double gpsTrackDeg;

  // Calibrated Aircraft Attitude (after cockpit mounting Tare)
  final double headingDeg; // 0..360° (0 = North, 90 = East)
  final double pitchDeg;   // -90..+90° (Nose up > 0)
  final double rollDeg;    // -180..+180° (Right bank > 0)

  // Raw Sensor Attitude (before cockpit Tare)
  final double rawHeadingDeg;
  final double rawPitchDeg;
  final double rawRollDeg;

  // Applied Tare Offsets (mounting calibration)
  final double tareHeadingOffsetDeg;
  final double tarePitchOffsetDeg;
  final double tareRollOffsetDeg;

  // Instantaneous Angular Rates (Gyroscope, deg/s) & Load Factor (Accelerometer, G)
  final double yawRateDps;
  final double pitchRateDps;
  final double rollRateDps;
  final double gLoadNormal;

  // Antenna mounting boresight in helicopter body frame (default zenith 90° El)
  final double antennaBoresightElDeg;
  final double antennaBoresightAzDeg;

  const AttitudeState({
    required this.timestamp,
    this.lat = 43.4367,
    this.lon = 5.2150,
    this.altM = 30.0,
    this.gpsAccuracyM = 0.0,
    this.headingDeg = 0.0,
    this.pitchDeg = 0.0,
    this.rollDeg = 0.0,
    this.groundSpeedKmh = 0.0,
    this.verticalSpeedMps = 0.0,
    this.gpsTrackDeg = 0.0,
    double? rawHeadingDeg,
    double? rawPitchDeg,
    double? rawRollDeg,
    this.tareHeadingOffsetDeg = 0.0,
    this.tarePitchOffsetDeg = 0.0,
    this.tareRollOffsetDeg = 0.0,
    this.yawRateDps = 0.0,
    this.pitchRateDps = 0.0,
    this.rollRateDps = 0.0,
    this.gLoadNormal = 1.0,
    this.antennaBoresightElDeg = 90.0,
    this.antennaBoresightAzDeg = 0.0,
  })  : rawHeadingDeg = rawHeadingDeg ?? headingDeg,
        rawPitchDeg = rawPitchDeg ?? pitchDeg,
        rawRollDeg = rawRollDeg ?? rollDeg;

  /// Ground speed in knots (kt), standard aviation unit.
  double get groundSpeedKts => groundSpeedKmh / 1.852;

  /// Helicopter Crab Angle (angle de dérive) in degrees [0..180]:
  /// Angular difference between aircraft nose Heading and actual GPS ground track.
  double get crabAngleDeg {
    double diff = (headingDeg - gpsTrackDeg).abs() % 360.0;
    if (diff > 180.0) {
      diff = 360.0 - diff;
    }
    return diff;
  }

  /// Signed drift angle (-180..+180°): positive when track is to the right of nose.
  double get signedDriftAngleDeg {
    double diff = (gpsTrackDeg - headingDeg + 540.0) % 360.0 - 180.0;
    return diff;
  }

  /// Total 3D tilt angle of the helicopter fuselage relative to local horizontal plane.
  double get totalTiltDeg {
    final pRad = pitchDeg * math.pi / 180.0;
    final rRad = rollDeg * math.pi / 180.0;
    final cosTilt = (math.cos(pRad) * math.cos(rRad)).clamp(-1.0, 1.0);
    return math.acos(cosTilt) * 180.0 / math.pi;
  }

  AttitudeState copyWith({
    DateTime? timestamp,
    double? lat,
    double? lon,
    double? altM,
    double? gpsAccuracyM,
    double? headingDeg,
    double? pitchDeg,
    double? rollDeg,
    double? groundSpeedKmh,
    double? verticalSpeedMps,
    double? gpsTrackDeg,
    double? rawHeadingDeg,
    double? rawPitchDeg,
    double? rawRollDeg,
    double? tareHeadingOffsetDeg,
    double? tarePitchOffsetDeg,
    double? tareRollOffsetDeg,
    double? yawRateDps,
    double? pitchRateDps,
    double? rollRateDps,
    double? gLoadNormal,
    double? antennaBoresightElDeg,
    double? antennaBoresightAzDeg,
  }) {
    return AttitudeState(
      timestamp: timestamp ?? this.timestamp,
      lat: lat ?? this.lat,
      lon: lon ?? this.lon,
      altM: altM ?? this.altM,
      gpsAccuracyM: gpsAccuracyM ?? this.gpsAccuracyM,
      headingDeg: headingDeg ?? this.headingDeg,
      pitchDeg: pitchDeg ?? this.pitchDeg,
      rollDeg: rollDeg ?? this.rollDeg,
      groundSpeedKmh: groundSpeedKmh ?? this.groundSpeedKmh,
      verticalSpeedMps: verticalSpeedMps ?? this.verticalSpeedMps,
      gpsTrackDeg: gpsTrackDeg ?? this.gpsTrackDeg,
      rawHeadingDeg: rawHeadingDeg ?? this.rawHeadingDeg,
      rawPitchDeg: rawPitchDeg ?? this.rawPitchDeg,
      rawRollDeg: rawRollDeg ?? this.rawRollDeg,
      tareHeadingOffsetDeg: tareHeadingOffsetDeg ?? this.tareHeadingOffsetDeg,
      tarePitchOffsetDeg: tarePitchOffsetDeg ?? this.tarePitchOffsetDeg,
      tareRollOffsetDeg: tareRollOffsetDeg ?? this.tareRollOffsetDeg,
      yawRateDps: yawRateDps ?? this.yawRateDps,
      pitchRateDps: pitchRateDps ?? this.pitchRateDps,
      rollRateDps: rollRateDps ?? this.rollRateDps,
      gLoadNormal: gLoadNormal ?? this.gLoadNormal,
      antennaBoresightElDeg: antennaBoresightElDeg ?? this.antennaBoresightElDeg,
      antennaBoresightAzDeg: antennaBoresightAzDeg ?? this.antennaBoresightAzDeg,
    );
  }
}

