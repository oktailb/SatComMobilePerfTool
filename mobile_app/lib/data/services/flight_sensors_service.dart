import 'dart:async';
import 'dart:math' as math;
import 'package:geolocator/geolocator.dart';
import 'package:sensors_plus/sensors_plus.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';

/// Passive Hardware Flight Sensor Acquisition Service (GPS + IMU).
/// Reads native smartphone GPS, Accelerometer, Gyroscope, and Magnetometer
/// in real time without imposing any flight patterns or artificial controls.
class FlightSensorsService {
  AttitudeState _state = AttitudeState(timestamp: DateTime.now());
  AttitudeState get currentState => _state;

  final _controller = StreamController<AttitudeState>.broadcast();
  Stream<AttitudeState> get attitudeStream => _controller.stream;

  StreamSubscription<Position>? _gpsSub;
  StreamSubscription<AccelerometerEvent>? _accelSub;
  StreamSubscription<GyroscopeEvent>? _gyroSub;
  StreamSubscription<MagnetometerEvent>? _magSub;

  // Raw sensor buffers
  double _ax = 0.0, _ay = 0.0, _az = 9.80665;
  double _mx = 0.0, _my = 1.0, _mz = 0.0;
  bool _hasMagnetometer = false;

  // Circular EMA smoothing state (to filter helicopter rotor & cabin vibrations)
  final double _alpha = 0.25;
  double? _smHx, _smHy, _smPitch, _smRoll;

  // Cockpit mounting tare offsets (in degrees)
  double _tareHeadingOffset = 0.0;
  double _tarePitchOffset = 0.0;
  double _tareRollOffset = 0.0;

  bool isGpsActive = false;
  bool isImuActive = false;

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

        // If device has no magnetometer and aircraft is moving, fall back heading to GPS track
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
        _state = _state.copyWith(
          timestamp: DateTime.now(),
          pitchRateDps: double.parse((ev.x * radToDeg).toStringAsFixed(2)),
          rollRateDps: double.parse((ev.y * radToDeg).toStringAsFixed(2)),
          yawRateDps: double.parse((ev.z * radToDeg).toStringAsFixed(2)),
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

  void _recomputeAttitude() {
    final normG = math.sqrt(_ax * _ax + _ay * _ay + _az * _az);
    if (normG < 0.1) return;

    final gLoad = normG / 9.80665;

    // Pitch & Roll from gravity vector (portrait/cockpit phone mount)
    final rawPitchRad = math.atan2(_ay, math.sqrt(_ax * _ax + _az * _az));
    final rawRollRad = math.atan2(-_ax, _az);

    final rawPitchDeg = rawPitchRad * 180.0 / math.pi;
    final rawRollDeg = rawRollRad * 180.0 / math.pi;

    // Tilt-compensated magnetic heading
    double rawHeadingDeg = _state.rawHeadingDeg;
    if (_hasMagnetometer) {
      final cosP = math.cos(rawPitchRad);
      final sinP = math.sin(rawPitchRad);
      final cosR = math.cos(rawRollRad);
      final sinR = math.sin(rawRollRad);

      final xh = _mx * cosR + _mz * sinR;
      final yh = _mx * sinP * sinR + _my * cosP - _mz * sinP * cosR;
      rawHeadingDeg = (math.atan2(-xh, yh) * 180.0 / math.pi + 360.0) % 360.0;
    }

    // Apply circular EMA smoothing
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

