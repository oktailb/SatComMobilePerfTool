import 'dart:async';
import 'dart:math' as math;
import 'package:geolocator/geolocator.dart';
import 'package:sensors_plus/sensors_plus.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';

/// Physical mounting orientation of the smartphone in the cockpit:
/// - [upright]: Standing / Portrait (screen facing pilot/FTE, back of phone -Z pointing toward nose).
/// - [flat]: Lying flat on kneeboard / console (screen facing UP, top of phone +Y pointing toward nose).
enum PhoneMountOrientation {
  upright('Debout'),
  flat('À plat');

  final String label;
  const PhoneMountOrientation(this.label);
}

/// Passive Hardware Flight Sensor Acquisition Service (GPS + IMU).
/// Uses a gimbal-lock-free 3D East-North-Up (ENU) rotation basis computed from
/// Gravity (accelerometer) and Magnetic Field (magnetometer), properly remapped
/// for either [PhoneMountOrientation.upright] or [PhoneMountOrientation.flat].
class FlightSensorsService {
  AttitudeState _state = AttitudeState(timestamp: DateTime.now());
  AttitudeState get currentState => _state;

  final _controller = StreamController<AttitudeState>.broadcast();
  Stream<AttitudeState> get attitudeStream => _controller.stream;

  StreamSubscription<Position>? _gpsSub;
  StreamSubscription<AccelerometerEvent>? _accelSub;
  StreamSubscription<GyroscopeEvent>? _gyroSub;
  StreamSubscription<MagnetometerEvent>? _magSub;

  // Default to upright (holding/mounted portrait in flight while viewing the screen)
  PhoneMountOrientation _mountOrientation = PhoneMountOrientation.upright;
  PhoneMountOrientation get mountOrientation => _mountOrientation;

  // Raw sensor buffers (Android/iOS device frame: +X right, +Y top, +Z out of screen)
  double _ax = 0.0, _ay = 9.80665, _az = 0.0;
  double _mx = 0.0, _my = 0.0, _mz = -40.0;
  bool _hasMagnetometer = false;

  // Circular EMA smoothing state (filters rotor & cabin vibrations)
  final double _alpha = 0.25;
  double? _smHx, _smHy, _smPitch, _smRoll;

  // Cockpit mounting tare offsets (in degrees)
  double _tareHeadingOffset = 0.0;
  double _tarePitchOffset = 0.0;
  double _tareRollOffset = 0.0;

  bool isGpsActive = false;
  bool isImuActive = false;

  void setMountOrientation(PhoneMountOrientation orientation) {
    if (_mountOrientation == orientation) return;
    _mountOrientation = orientation;
    // Reset smoothing buffers & pitch/roll tare when switching between upright & flat
    _smHx = null;
    _smHy = null;
    _smPitch = null;
    _smRoll = null;
    _tarePitchOffset = 0.0;
    _tareRollOffset = 0.0;
    _recomputeAttitude();
  }

  void toggleMountOrientation() {
    setMountOrientation(
      _mountOrientation == PhoneMountOrientation.upright
          ? PhoneMountOrientation.flat
          : PhoneMountOrientation.upright,
    );
  }

  Future<void> start() async {
    await _startGps();
    _startImu();
  }

  Future<void> _startGps() async {
    try {
      bool serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) return;

      LocationPermission permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return;
      }

      isGpsActive = true;
      double? prevAlt;
      DateTime? prevTime;

      _gpsSub = Geolocator.getPositionStream(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.bestForNavigation,
          distanceFilter: 0,
        ),
      ).listen((Position pos) {
        final now = DateTime.now();
        double vSpeed = _state.verticalSpeedMps;
        if (prevAlt != null && prevTime != null) {
          final dt = now.difference(prevTime!).inMilliseconds / 1000.0;
          if (dt > 0.2) {
            vSpeed = double.parse(((pos.altitude - prevAlt!) / dt).toStringAsFixed(2));
          }
        }
        prevAlt = pos.altitude;
        prevTime = now;

        final speedKmh = math.max(0.0, pos.speed * 3.6);
        final trackDeg = pos.heading >= 0 ? (pos.heading % 360.0) : _state.gpsTrackDeg;

        double hdg = _state.headingDeg;
        if (!_hasMagnetometer && speedKmh > 5.0) {
          hdg = (trackDeg - _tareHeadingOffset + 360.0) % 360.0;
        }

        _state = _state.copyWith(
          timestamp: now,
          lat: double.parse(pos.latitude.toStringAsFixed(6)),
          lon: double.parse(pos.longitude.toStringAsFixed(6)),
          altM: double.parse(pos.altitude.toStringAsFixed(1)),
          gpsAccuracyM: double.parse(pos.accuracy.toStringAsFixed(1)),
          groundSpeedKmh: double.parse(speedKmh.toStringAsFixed(1)),
          verticalSpeedMps: vSpeed,
          gpsTrackDeg: double.parse(trackDeg.toStringAsFixed(1)),
          headingDeg: hdg,
        );
        _controller.add(_state);
      }, onError: (_) {});
    } catch (_) {
      isGpsActive = false;
    }
  }

  void _startImu() {
    try {
      isImuActive = true;

      _accelSub = accelerometerEventStream(
        samplingPeriod: SensorInterval.gameInterval,
      ).listen((AccelerometerEvent ev) {
        _ax = ev.x;
        _ay = ev.y;
        _az = ev.z;
        _recomputeAttitude();
      }, onError: (_) {});

      _gyroSub = gyroscopeEventStream(
        samplingPeriod: SensorInterval.gameInterval,
      ).listen((GyroscopeEvent ev) {
        const radToDeg = 180.0 / math.pi;
        // Map device gyroscope rates to aircraft body axes (Pitch+, Roll+ right, Yaw+ right/CW)
        double pitchRate;
        double rollRate;
        double yawRate;
        if (_mountOrientation == PhoneMountOrientation.upright) {
          // Upright (screen facing user, -Z = nose, +X = right, +Y = up):
          // Pitch up = +ev.x, Right bank (CW looking forward along -Z) = -ev.z, Right turn yaw (CW around +Y) = -ev.y
          pitchRate = ev.x * radToDeg;
          rollRate = -ev.z * radToDeg;
          yawRate = -ev.y * radToDeg;
        } else {
          // Flat (screen facing UP, +Y = nose, +X = right, +Z = up):
          // Pitch up = +ev.x, Right bank (CW looking forward along +Y) = +ev.y, Right turn yaw (CW around +Z) = -ev.z
          pitchRate = ev.x * radToDeg;
          rollRate = ev.y * radToDeg;
          yawRate = -ev.z * radToDeg;
        }
        _state = _state.copyWith(
          timestamp: DateTime.now(),
          pitchRateDps: double.parse(pitchRate.toStringAsFixed(2)),
          rollRateDps: double.parse(rollRate.toStringAsFixed(2)),
          yawRateDps: double.parse(yawRate.toStringAsFixed(2)),
        );
      }, onError: (_) {});

      _magSub = magnetometerEventStream(
        samplingPeriod: SensorInterval.gameInterval,
      ).listen((MagnetometerEvent ev) {
        _mx = ev.x;
        _my = ev.y;
        _mz = ev.z;
        _hasMagnetometer = true;
        _recomputeAttitude();
      }, onError: (_) {});
    } catch (_) {
      isImuActive = false;
    }
  }

  /// Pure static 3D ENU attitude solver (exposed for unit testing).
  /// Given accelerometer (gravity reaction = World Up) and magnetometer vectors in
  /// device frame (+X right, +Y top, +Z out of screen), returns (headingDeg, pitchDeg, rollDeg).
  static (double, double, double) computeAttitudeFromVectors({
    required double ax,
    required double ay,
    required double az,
    required double mx,
    required double my,
    required double mz,
    required PhoneMountOrientation orientation,
    bool hasMagnetometer = true,
    double fallbackHeadingDeg = 0.0,
  }) {
    final normG = math.sqrt(ax * ax + ay * ay + az * az);
    if (normG < 0.1) return (fallbackHeadingDeg, 0.0, 0.0);

    // 1. World UP unit vector U in device coordinates (accelerometer measures reaction to gravity = +Up)
    final ux = ax / normG;
    final uy = ay / normG;
    final uz = az / normG;

    // 2. Aircraft body axes expressed in device coordinates:
    //    F = Forward (Nose), R = Right (Starboard), U_ac = Aircraft Roof Up
    double fx, fy, fz;
    double rx, ry, rz;
    double acUx, acUy, acUz;

    if (orientation == PhoneMountOrientation.upright) {
      // Standing upright (screen facing operator, back of phone -Z points forward toward nose)
      fx = 0.0; fy = 0.0; fz = -1.0;
      rx = 1.0; ry = 0.0; rz = 0.0;
      acUx = 0.0; acUy = 1.0; acUz = 0.0;
    } else {
      // Lying flat (screen facing up, top of phone +Y points forward toward nose)
      fx = 0.0; fy = 1.0; fz = 0.0;
      rx = 1.0; ry = 0.0; rz = 0.0;
      acUx = 0.0; acUy = 0.0; acUz = 1.0;
    }

    // 3. Pitch & Roll from World UP projection onto Aircraft Body Frame (zero gimbal lock):
    //    Pitch > 0 when nose (F) tilts toward World UP (U)
    final fDotU = (fx * ux + fy * uy + fz * uz).clamp(-1.0, 1.0);
    final pitchDeg = math.asin(fDotU) * 180.0 / math.pi;

    //    Roll > 0 when right wing (R) drops down (R.U < 0)
    final rDotU = rx * ux + ry * uy + rz * uz;
    final acUDotU = acUx * ux + acUy * uy + acUz * uz;
    final rollDeg = math.atan2(-rDotU, acUDotU) * 180.0 / math.pi;

    // 4. Heading (0° = North, 90° = East, CW) using full 3D East-North-Up basis:
    //    E = M x U (World East in device frame), N = U x E (World North in device frame)
    double headingDeg = fallbackHeadingDeg;
    if (hasMagnetometer) {
      final exRaw = my * uz - mz * uy;
      final eyRaw = mz * ux - mx * uz;
      final ezRaw = mx * uy - my * ux;
      final normE = math.sqrt(exRaw * exRaw + eyRaw * eyRaw + ezRaw * ezRaw);

      if (normE > 0.1) {
        final ex = exRaw / normE;
        final ey = eyRaw / normE;
        final ez = ezRaw / normE;

        // N = U x E
        final nx = uy * ez - uz * ey;
        final ny = uz * ex - ux * ez;
        final nz = ux * ey - uy * ex;

        // Project Aircraft Forward vector F onto horizontal (East, North) plane
        final fEast = fx * ex + fy * ey + fz * ez;
        final fNorth = fx * nx + fy * ny + fz * nz;

        headingDeg = (math.atan2(fEast, fNorth) * 180.0 / math.pi + 360.0) % 360.0;
      }
    }

    return (headingDeg, pitchDeg, rollDeg);
  }

  void _recomputeAttitude() {
    final normG = math.sqrt(_ax * _ax + _ay * _ay + _az * _az);
    if (normG < 0.1) return;
    final gLoad = normG / 9.80665;

    final att = computeAttitudeFromVectors(
      ax: _ax,
      ay: _ay,
      az: _az,
      mx: _mx,
      my: _my,
      mz: _mz,
      orientation: _mountOrientation,
      hasMagnetometer: _hasMagnetometer,
      fallbackHeadingDeg: _state.rawHeadingDeg,
    );

    final rawHeadingDeg = att.$1;
    final rawPitchDeg = att.$2;
    final rawRollDeg = att.$3;

    // Circular EMA smoothing for Heading + linear EMA for Pitch & Roll
    final hRad = rawHeadingDeg * math.pi / 180.0;
    final hx = math.cos(hRad);
    final hy = math.sin(hRad);

    if (_smHx == null) {
      _smHx = hx;
      _smHy = hy;
      _smPitch = rawPitchDeg;
      _smRoll = rawRollDeg;
    } else {
      _smHx = _alpha * hx + (1.0 - _alpha) * _smHx!;
      _smHy = _alpha * hy + (1.0 - _alpha) * _smHy!;
      _smPitch = _alpha * rawPitchDeg + (1.0 - _alpha) * _smPitch!;
      _smRoll = _alpha * rawRollDeg + (1.0 - _alpha) * _smRoll!;
    }

    final smoothRawHeading = (math.atan2(_smHy!, _smHx!) * 180.0 / math.pi + 360.0) % 360.0;
    final smoothRawPitch = _smPitch!;
    final smoothRawRoll = _smRoll!;

    // Apply Cockpit Mounting Tare
    final calHeading = (smoothRawHeading - _tareHeadingOffset + 360.0) % 360.0;
    final calPitch = (smoothRawPitch - _tarePitchOffset).clamp(-90.0, 90.0);
    final calRoll = (smoothRawRoll - _tareRollOffset).clamp(-180.0, 180.0);

    _state = _state.copyWith(
      timestamp: DateTime.now(),
      headingDeg: double.parse(calHeading.toStringAsFixed(1)),
      pitchDeg: double.parse(calPitch.toStringAsFixed(1)),
      rollDeg: double.parse(calRoll.toStringAsFixed(1)),
      rawHeadingDeg: double.parse(smoothRawHeading.toStringAsFixed(1)),
      rawPitchDeg: double.parse(smoothRawPitch.toStringAsFixed(1)),
      rawRollDeg: double.parse(smoothRawRoll.toStringAsFixed(1)),
      tareHeadingOffsetDeg: double.parse(_tareHeadingOffset.toStringAsFixed(1)),
      tarePitchOffsetDeg: double.parse(_tarePitchOffset.toStringAsFixed(1)),
      tareRollOffsetDeg: double.parse(_tareRollOffset.toStringAsFixed(1)),
      gLoadNormal: double.parse(gLoad.toStringAsFixed(2)),
    );
    _controller.add(_state);
  }

  /// Calibrates Pitch & Roll to 0.0° for the phone's physical bracket angle in the cockpit.
  void calibratePitchRollTare() {
    _tarePitchOffset = _state.rawPitchDeg;
    _tareRollOffset = _state.rawRollDeg;
    _recomputeAttitude();
  }

  /// Resets cockpit mounting tare offsets back to 0.0°.
  void resetTare() {
    _tareHeadingOffset = 0.0;
    _tarePitchOffset = 0.0;
    _tareRollOffset = 0.0;
    _recomputeAttitude();
  }

  void dispose() {
    _gpsSub?.cancel();
    _accelSub?.cancel();
    _gyroSub?.cancel();
    _magSub?.cancel();
    _controller.close();
  }
}
