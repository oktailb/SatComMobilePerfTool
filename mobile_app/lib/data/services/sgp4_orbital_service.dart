import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/services.dart' show rootBundle;
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';

/// Complete 3D positional, angular, kinematic, and RF link state of a satellite
/// relative to both the Earth (ECEF / Geodetic / NED) and the Helicopter Body-Frame.
class SatellitePosition {
  final String name;
  final int noradId;

  // Geodetic Sub-Satellite Point & Orbital Altitude
  final double subLat;
  final double subLon;
  final double orbitalAltKm;

  // Earth-Centered Earth-Fixed (ECEF) Cartesian Position (km) & Velocity (km/s)
  final double ecefXKm;
  final double ecefYKm;
  final double ecefZKm;
  final double velEcefXKmS;
  final double velEcefYKmS;
  final double velEcefZKmS;

  // Topocentric Local Horizon Frame (NED: North-East-Down)
  final double azimuthDeg;
  final double elevationDeg;
  final double distanceKm; // Slant range (km)
  final double centralEarthAngleDeg;

  // Kinematics & Radio-Frequency Link Budget Parameters
  final double rangeRateKmPerS;       // Radial velocity (km/s)
  final double dopplerShiftHz;        // Carrier Doppler shift (Hz)
  final double propagationDelayMs;    // One-way light time (ms)
  final double freeSpacePathLossDb;   // FSPL (dB)
  final double carrierFreqGhz;

  // Helicopter 3D Body-Frame Coordinates (compensated for Heading, Pitch, Roll)
  final double relAzimuthDeg;         // 0° = Nose, 90° = Right, 180° = Tail, 270° = Left
  final double relElevationDeg;       // Elevation above fuselage roof plane (-90°..+90°)
  final double offBoresightDeg;       // Angle off antenna zenith axis (0°..180°)

  // Airframe & Rotor Obstruction Analysis
  final bool isMasked;
  final bool inRotorZone;
  final String maskStatus;

  const SatellitePosition({
    required this.name,
    required this.noradId,
    required this.subLat,
    required this.subLon,
    required this.orbitalAltKm,
    required this.ecefXKm,
    required this.ecefYKm,
    required this.ecefZKm,
    required this.velEcefXKmS,
    required this.velEcefYKmS,
    required this.velEcefZKmS,
    required this.azimuthDeg,
    required this.elevationDeg,
    required this.distanceKm,
    required this.centralEarthAngleDeg,
    required this.rangeRateKmPerS,
    required this.dopplerShiftHz,
    required this.propagationDelayMs,
    required this.freeSpacePathLossDb,
    required this.carrierFreqGhz,
    required this.relAzimuthDeg,
    required this.relElevationDeg,
    required this.offBoresightDeg,
    required this.isMasked,
    required this.inRotorZone,
    required this.maskStatus,
  });

  Map<String, dynamic> toJson() => {
        'name': name,
        'norad_id': noradId,
        'sub_lat': subLat,
        'sub_lon': subLon,
        'orbital_alt_km': orbitalAltKm,
        'ecef_x_km': ecefXKm,
        'ecef_y_km': ecefYKm,
        'ecef_z_km': ecefZKm,
        'vel_ecef_x_kms': velEcefXKmS,
        'vel_ecef_y_kms': velEcefYKmS,
        'vel_ecef_z_kms': velEcefZKmS,
        'azimuth_deg': azimuthDeg,
        'elevation_deg': elevationDeg,
        'distance_km': distanceKm,
        'central_earth_angle_deg': centralEarthAngleDeg,
        'range_rate_km_s': rangeRateKmPerS,
        'doppler_shift_hz': dopplerShiftHz,
        'propagation_delay_ms': propagationDelayMs,
        'fspl_db': freeSpacePathLossDb,
        'carrier_freq_ghz': carrierFreqGhz,
        'rel_azimuth_deg': relAzimuthDeg,
        'rel_elevation_deg': relElevationDeg,
        'off_boresight_deg': offBoresightDeg,
        'is_masked': isMasked,
        'in_rotor_zone': inRotorZone,
        'mask_status': maskStatus,
      };
}

/// Geographic ground coverage footprint of a satellite on the 2D Map.
class SatelliteFootprint {
  final String name;
  final int noradId;
  final double lat;
  final double lon;
  final double altKm;
  final double minElevationDeg;
  final double psiDeg;
  final double footprintRadiusKm;
  final bool coversObserver;

  const SatelliteFootprint({
    required this.name,
    required this.noradId,
    required this.lat,
    required this.lon,
    required this.altKm,
    required this.minElevationDeg,
    required this.psiDeg,
    required this.footprintRadiusKm,
    required this.coversObserver,
  });
}

class OrbitalComputationResult {
  final List<SatellitePosition> visibleSatellites;
  final List<SatelliteFootprint> footprints;
  final int totalVisibleAboveHorizon;

  const OrbitalComputationResult({
    required this.visibleSatellites,
    required this.footprints,
    this.totalVisibleAboveHorizon = 0,
  });
}

/// Parsed Two-Line Element (TLE) orbital record for SGP4 / J2 propagation.
class TleElement {
  final String name;
  final int noradId;
  final int epochYear;
  final double epochDay;
  final double inclinationDeg;
  final double raanDeg;
  final double eccentricity;
  final double argPerigeeDeg;
  final double meanAnomalyDeg;
  final double meanMotionRevPerDay;
  final DateTime epochUtc;

  const TleElement({
    required this.name,
    required this.noradId,
    required this.epochYear,
    required this.epochDay,
    required this.inclinationDeg,
    required this.raanDeg,
    required this.eccentricity,
    required this.argPerigeeDeg,
    required this.meanAnomalyDeg,
    required this.meanMotionRevPerDay,
    required this.epochUtc,
  });

  static TleElement? parse(String line0, String line1, String line2) {
    try {
      if (!line1.startsWith('1 ') || !line2.startsWith('2 ')) return null;
      final noradStr = line1.substring(2, 7).trim();
      final noradId = int.tryParse(noradStr) ?? 0;

      final epochYr2 = int.parse(line1.substring(18, 20).trim());
      final epochYear = epochYr2 < 57 ? 2000 + epochYr2 : 1900 + epochYr2;
      final epochDay = double.parse(line1.substring(20, 32).trim());

      final incDeg = double.parse(line2.substring(8, 16).trim());
      final raanDeg = double.parse(line2.substring(17, 25).trim());
      final eccStr = '0.${line2.substring(26, 33).trim()}';
      final ecc = double.parse(eccStr);
      final argPDeg = double.parse(line2.substring(34, 42).trim());
      final maDeg = double.parse(line2.substring(43, 51).trim());
      final mmRevDay = double.parse(line2.substring(52, 63).trim());

      final jan1 = DateTime.utc(epochYear, 1, 1);
      final msOffset = ((epochDay - 1.0) * 86400000.0).round();
      final epochUtc = jan1.add(Duration(milliseconds: msOffset));

      return TleElement(
        name: line0.trim(),
        noradId: noradId,
        epochYear: epochYear,
        epochDay: epochDay,
        inclinationDeg: incDeg,
        raanDeg: raanDeg,
        eccentricity: ecc,
        argPerigeeDeg: argPDeg,
        meanAnomalyDeg: maDeg,
        meanMotionRevPerDay: mmRevDay,
        epochUtc: epochUtc,
      );
    } catch (_) {
      return null;
    }
  }
}

/// Real-time SGP4 / J2 Orbital Propagation & Helicopter Body-Frame Geometry Engine.
/// Automatically refreshes TLEs from CelesTrak on startup and caches them on device storage.
class Sgp4OrbitalService {
  static const Map<String, String> _assetFiles = {
    'Starlink': 'assets/tle/starlink.tle',
    'OneWeb': 'assets/tle/oneweb.tle',
    'Iridium NEXT': 'assets/tle/iridium_next.tle',
    'GPS (NAVSTAR)': 'assets/tle/gps_(navstar).tle',
  };

  static const Map<String, String> _celestrakUrls = {
    'Starlink': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle',
    'OneWeb': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=oneweb&FORMAT=tle',
    'Iridium NEXT': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium-NEXT&FORMAT=tle',
    'GPS (NAVSTAR)': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=gps-ops&FORMAT=tle',
  };

  static double carrierFrequencyGhz(String constellation) {
    final c = constellation.toLowerCase();
    if (c.contains('starlink')) return 11.7;
    if (c.contains('oneweb')) return 11.7;
    if (c.contains('iridium')) return 1.621;
    if (c.contains('gps')) return 1.57542;
    return 11.7;
  }

  static double nominalMinElevationDeg(String constellation) {
    final c = constellation.toLowerCase();
    if (c.contains('starlink')) return 25.0;
    if (c.contains('oneweb')) return 15.0;
    if (c.contains('iridium')) return 8.2;
    if (c.contains('gps')) return 5.0;
    return 10.0;
  }

  String currentConstellation = 'Starlink';
  List<TleElement> _satellites = [];
  final Set<String> _refreshedOnlineThisSession = {};
  bool isLastLoadFromOnlineOrCache = false;

  int get satelliteCount => _satellites.length;

  Future<File?> _getDeviceCachedTleFile(String name) async {
    try {
      final dir = await getApplicationDocumentsDirectory();
      final cacheDir = Directory('${dir.path}/tle_cache');
      if (!cacheDir.existsSync()) {
        cacheDir.createSync(recursive: true);
      }
      final safeName = name.replaceAll(' ', '_').toLowerCase();
      return File('${cacheDir.path}/$safeName.tle');
    } catch (_) {
      return null;
    }
  }

  /// Loads TLE constellation:
  /// 1. If [forceOnlineUpdate] is true, downloads fresh TLEs from CelesTrak and persists them on device.
  /// 2. Otherwise loads from the persistent device cache (if previously downloaded), or bundled assets.
  Future<int> loadConstellation(String name, {bool forceOnlineUpdate = false}) async {
    currentConstellation = name;
    String? rawTle;
    final cacheFile = await _getDeviceCachedTleFile(name);

    if (forceOnlineUpdate) {
      final url = _celestrakUrls[name];
      if (url != null) {
        try {
          final resp = await http
              .get(Uri.parse(url))
              .timeout(const Duration(seconds: 5));
          if (resp.statusCode == 200 && resp.body.length > 100) {
            rawTle = resp.body;
            _refreshedOnlineThisSession.add(name);
            isLastLoadFromOnlineOrCache = true;
            if (cacheFile != null) {
              await cacheFile.writeAsString(rawTle, flush: true);
            }
          }
        } catch (_) {}
      }
    }

    // Check persistent device cache from previous online update
    if (rawTle == null && cacheFile != null && cacheFile.existsSync()) {
      try {
        final cached = await cacheFile.readAsString();
        if (cached.length > 100) {
          rawTle = cached;
          isLastLoadFromOnlineOrCache = true;
        }
      } catch (_) {}
    }

    // Fallback to bundled asset TLE
    if (rawTle == null) {
      final assetPath = _assetFiles[name] ?? 'assets/tle/starlink.tle';
      try {
        final content = await rootBundle.loadString(assetPath);
        if (content.length > 100) {
          rawTle = content;
          isLastLoadFromOnlineOrCache = false;
        }
      } catch (_) {}
    }

    rawTle ??= _embeddedFallbackTle(name);

    final lines = rawTle
        .split(RegExp(r'\r?\n'))
        .map((l) => l.trim())
        .where((l) => l.isNotEmpty)
        .toList();

    final parsed = <TleElement>[];
    for (int i = 0; i <= lines.length - 3; i++) {
      if (lines[i + 1].startsWith('1 ') && lines[i + 2].startsWith('2 ')) {
        final tle = TleElement.parse(lines[i], lines[i + 1], lines[i + 2]);
        if (tle != null) {
          parsed.add(tle);
        }
        i += 2;
      }
    }

    _satellites = parsed;
    return _satellites.length;
  }

  /// Whether [name] has already been refreshed from CelesTrak during this app launch.
  bool wasRefreshedOnlineThisSession(String name) =>
      _refreshedOnlineThisSession.contains(name);

  /// Maximum number of most relevant satellites (highest elevation / closest slant range)
  /// kept for map display, compass Skyview, and JSON/CSV recording to avoid
  /// visual clutter and oversized post-processing files.
  static const int maxRelevantSatellites = 8;

  /// Computes visible satellites, 3D helicopter body-frame angles, RF parameters,
  /// and ground coverage footprints at the given observer coordinates and attitude.
  OrbitalComputationResult computeSkyAndFootprints({
    required double lat,
    required double lon,
    required double altM,
    required double headingDeg,
    required double pitchDeg,
    required double rollDeg,
    double minElevationDeg = 5.0,
    double antennaBoresightElDeg = 90.0,
    double antennaBoresightAzDeg = 0.0,
    int maxSatellites = maxRelevantSatellites,
    DateTime? utcNow,
  }) {
    final now = (utcNow ?? DateTime.now()).toUtc();
    if (_satellites.isEmpty) {
      final fallback = _embeddedFallbackTle(currentConstellation);
      final lines = fallback
          .split(RegExp(r'\r?\n'))
          .map((l) => l.trim())
          .where((l) => l.isNotEmpty)
          .toList();
      for (int i = 0; i <= lines.length - 3; i += 3) {
        final tle = TleElement.parse(lines[i], lines[i + 1], lines[i + 2]);
        if (tle != null) _satellites.add(tle);
      }
    }

    const double aEarth = 6378.137;
    const double e2Earth = 0.00669437999014;
    final latRad = lat * math.pi / 180.0;
    final lonRad = lon * math.pi / 180.0;
    final sinLat = math.sin(latRad);
    final cosLat = math.cos(latRad);
    final sinLon = math.sin(lonRad);
    final cosLon = math.cos(lonRad);

    final altKm = altM / 1000.0;
    final nPrime = aEarth / math.sqrt(1.0 - e2Earth * sinLat * sinLat);
    final obsX = (nPrime + altKm) * cosLat * cosLon;
    final obsY = (nPrime + altKm) * cosLat * sinLon;
    final obsZ = (nPrime * (1.0 - e2Earth) + altKm) * sinLat;

    final rNedToBody = _eulerNedToBodyMatrix(headingDeg, pitchDeg, rollDeg);

    final bsElRad = antennaBoresightElDeg * math.pi / 180.0;
    final bsAzRad = antennaBoresightAzDeg * math.pi / 180.0;
    final bsX = math.cos(bsElRad) * math.cos(bsAzRad);
    final bsY = math.cos(bsElRad) * math.sin(bsAzRad);
    final bsZ = -math.sin(bsElRad);

    final freqGhz = carrierFrequencyGhz(currentConstellation);
    final fpMinElDeg = nominalMinElevationDeg(currentConstellation);
    final fpMinElRad = fpMinElDeg * math.pi / 180.0;
    final cosFpMinEl = math.cos(fpMinElRad);
    const double rEarthMeanKm = 6371.0;

    final visibleList = <SatellitePosition>[];
    final footprintList = <SatelliteFootprint>[];

    final gmstRad = _greenwichMeanSiderealTimeRad(now);

    // If a constellation has > 1000 satellites (e.g. full live Starlink ~6000 sats),
    // keep all covering/regional footprints within ~45° of observer to keep UI rendering at 60 FPS.
    final isMegaConstellation = _satellites.length > 800;

    for (final tle in _satellites) {
      final stateEcef = _propagateSgp4J2Ecef(tle, now, gmstRad);
      final sx = stateEcef[0];
      final sy = stateEcef[1];
      final sz = stateEcef[2];
      final vx = stateEcef[3];
      final vy = stateEcef[4];
      final vz = stateEcef[5];

      final rMag = math.sqrt(sx * sx + sy * sy + sz * sz);
      final subLatRad = math.asin((sz / rMag).clamp(-1.0, 1.0));
      final subLonRad = math.atan2(sy, sx);
      final subLatDeg = subLatRad * 180.0 / math.pi;
      final subLonDeg = subLonRad * 180.0 / math.pi;
      final satAltKm = math.max(150.0, rMag - rEarthMeanKm);

      final dLon = subLonRad - lonRad;
      final cosCentral = (sinLat * math.sin(subLatRad) +
              cosLat * math.cos(subLatRad) * math.cos(dLon))
          .clamp(-1.0, 1.0);
      final centralAngleRad = math.acos(cosCentral);
      final centralAngleDeg = centralAngleRad * 180.0 / math.pi;

      final ratio = ((rEarthMeanKm / (rEarthMeanKm + satAltKm)) * cosFpMinEl).clamp(-1.0, 1.0);
      final psiMaxRad = math.max(0.0, math.acos(ratio) - fpMinElRad);
      final psiMaxDeg = psiMaxRad * 180.0 / math.pi;
      final fpRadiusKm = rEarthMeanKm * psiMaxRad;
      final coversObs = centralAngleRad <= psiMaxRad;

      if (!isMegaConstellation || coversObs || centralAngleDeg <= 35.0) {
        footprintList.add(SatelliteFootprint(
          name: tle.name,
          noradId: tle.noradId,
          lat: _round(subLatDeg, 4),
          lon: _round(subLonDeg, 4),
          altKm: _round(satAltKm, 1),
          minElevationDeg: fpMinElDeg,
          psiDeg: _round(psiMaxDeg, 2),
          footprintRadiusKm: _round(fpRadiusKm, 1),
          coversObserver: coversObs,
        ));
      }

      // Fast horizon cull for mega-constellations (> 65° central angle cannot be above horizon in LEO)
      if (isMegaConstellation && centralAngleDeg > 65.0) continue;

      final dx = sx - obsX;
      final dy = sy - obsY;
      final dz = sz - obsZ;
      final rangeKm = math.sqrt(dx * dx + dy * dy + dz * dz);
      if (rangeKm < 1.0) continue;

      final north = -sinLat * cosLon * dx - sinLat * sinLon * dy + cosLat * dz;
      final east = -sinLon * dx + cosLon * dy;
      final up = cosLat * cosLon * dx + cosLat * sinLon * dy + sinLat * dz;
      final down = -up;

      final elRad = math.asin((up / rangeKm).clamp(-1.0, 1.0));
      final elDeg = elRad * 180.0 / math.pi;

      if (elDeg < minElevationDeg) continue;

      final azRad = math.atan2(east, north);
      final azDeg = (azRad * 180.0 / math.pi + 360.0) % 360.0;

      final rangeRateKmS = (dx * vx + dy * vy + dz * vz) / rangeKm;

      const double cKmPerS = 299792.458;
      final dopplerHz = -(rangeRateKmS / cKmPerS) * (freqGhz * 1e9);
      final propDelayMs = (rangeKm / cKmPerS) * 1000.0;
      final fsplDb = 20.0 * (math.log(rangeKm) / math.ln10) +
          20.0 * (math.log(freqGhz) / math.ln10) +
          92.45;

      final uNorth = north / rangeKm;
      final uEast = east / rangeKm;
      final uDown = down / rangeKm;

      final bx = rNedToBody[0][0] * uNorth + rNedToBody[0][1] * uEast + rNedToBody[0][2] * uDown;
      final by = rNedToBody[1][0] * uNorth + rNedToBody[1][1] * uEast + rNedToBody[1][2] * uDown;
      final bz = rNedToBody[2][0] * uNorth + rNedToBody[2][1] * uEast + rNedToBody[2][2] * uDown;

      final relAzDeg = (math.atan2(by, bx) * 180.0 / math.pi + 360.0) % 360.0;
      final relElDeg = math.asin((-bz).clamp(-1.0, 1.0)) * 180.0 / math.pi;

      final cosOff = (bx * bsX + by * bsY + bz * bsZ).clamp(-1.0, 1.0);
      final offBoresightDeg = math.acos(cosOff) * 180.0 / math.pi;

      final maskEval = _evaluateHelicopterMasking(relAzDeg, relElDeg);

      visibleList.add(SatellitePosition(
        name: tle.name,
        noradId: tle.noradId,
        subLat: _round(subLatDeg, 4),
        subLon: _round(subLonDeg, 4),
        orbitalAltKm: _round(satAltKm, 1),
        ecefXKm: _round(sx, 2),
        ecefYKm: _round(sy, 2),
        ecefZKm: _round(sz, 2),
        velEcefXKmS: _round(vx, 3),
        velEcefYKmS: _round(vy, 3),
        velEcefZKmS: _round(vz, 3),
        azimuthDeg: _round(azDeg, 2),
        elevationDeg: _round(elDeg, 2),
        distanceKm: _round(rangeKm, 1),
        centralEarthAngleDeg: _round(centralAngleDeg, 2),
        rangeRateKmPerS: _round(rangeRateKmS, 3),
        dopplerShiftHz: _round(dopplerHz, 1),
        propagationDelayMs: _round(propDelayMs, 3),
        freeSpacePathLossDb: _round(fsplDb, 2),
        carrierFreqGhz: freqGhz,
        relAzimuthDeg: _round(relAzDeg, 2),
        relElevationDeg: _round(relElDeg, 2),
        offBoresightDeg: _round(offBoresightDeg, 2),
        isMasked: maskEval.$1,
        inRotorZone: maskEval.$2,
        maskStatus: maskEval.$3,
      ));
    }

    // Sort visible satellites by highest elevation first (closest / best LOS first)
    visibleList.sort((a, b) => b.elevationDeg.compareTo(a.elevationDeg));
    final totalAboveHorizon = visibleList.length;

    // Keep only the top N (default 8) most relevant satellites for display and recording
    final topVisible = visibleList.length > maxSatellites
        ? visibleList.sublist(0, maxSatellites)
        : visibleList;

    // Keep footprints ONLY for the top relevant visible satellites so the map is never flooded
    final topNames = topVisible.map((s) => s.name).toSet();
    var relevantFootprints =
        footprintList.where((fp) => topNames.contains(fp.name)).toList();
    if (relevantFootprints.isEmpty && footprintList.isNotEmpty) {
      relevantFootprints = footprintList.take(maxSatellites).toList();
    }

    return OrbitalComputationResult(
      visibleSatellites: topVisible,
      footprints: relevantFootprints,
      totalVisibleAboveHorizon: totalAboveHorizon,
    );
  }

  static List<double> _propagateSgp4J2Ecef(TleElement tle, DateTime utcNow, double gmstRad) {
    const double mu = 398600.4418;
    const double rEarth = 6378.137;
    const double j2 = 1.08262668e-3;
    const double omegaEarth = 7.2921150e-5;

    final dtSec = utcNow.difference(tle.epochUtc).inMilliseconds / 1000.0;

    final n0 = tle.meanMotionRevPerDay * 2.0 * math.pi / 86400.0;
    final a0 = math.pow(mu / (n0 * n0), 1.0 / 3.0).toDouble();
    final e = tle.eccentricity.clamp(0.0, 0.99);
    final incRad = tle.inclinationDeg * math.pi / 180.0;
    final cosI = math.cos(incRad);
    final sinI = math.sin(incRad);

    final p = a0 * (1.0 - e * e);
    final j2Factor = 1.5 * j2 * (rEarth * rEarth) / (p * p) * n0;

    final raanDot = -j2Factor * cosI;
    final argPDot = 0.5 * j2Factor * (5.0 * cosI * cosI - 1.0);
    final maDot = n0 + 0.5 * j2Factor * math.sqrt(1.0 - e * e) * (3.0 * cosI * cosI - 1.0);

    final raan = (tle.raanDeg * math.pi / 180.0 + raanDot * dtSec) % (2.0 * math.pi);
    final argP = (tle.argPerigeeDeg * math.pi / 180.0 + argPDot * dtSec) % (2.0 * math.pi);
    final M = (tle.meanAnomalyDeg * math.pi / 180.0 + maDot * dtSec) % (2.0 * math.pi);

    double E = M;
    for (int iter = 0; iter < 6; iter++) {
      final f = E - e * math.sin(E) - M;
      final fPrime = 1.0 - e * math.cos(E);
      E = E - f / fPrime;
    }

    final sinE = math.sin(E);
    final cosE = math.cos(E);
    final sqrtOneMinusE2 = math.sqrt(1.0 - e * e);

    final nu = math.atan2(sqrtOneMinusE2 * sinE, cosE - e);
    final r = a0 * (1.0 - e * cosE);

    final u = argP + nu;
    final cosU = math.cos(u);
    final sinU = math.sin(u);
    final cosRaan = math.cos(raan);
    final sinRaan = math.sin(raan);

    final xEci = r * (cosRaan * cosU - sinRaan * sinU * cosI);
    final yEci = r * (sinRaan * cosU + cosRaan * sinU * cosI);
    final zEci = r * (sinU * sinI);

    final eDot = n0 / (1.0 - e * cosE);
    final rDot = a0 * e * sinE * eDot;
    final rNuDot = a0 * sqrtOneMinusE2 * eDot;

    final vxOrb = rDot * cosU - rNuDot * sinU;
    final vyOrb = rDot * sinU + rNuDot * cosU;

    final vxEci = cosRaan * vxOrb - sinRaan * vyOrb * cosI;
    final vyEci = sinRaan * vxOrb + cosRaan * vyOrb * cosI;
    final vzEci = vyOrb * sinI;

    final cosG = math.cos(gmstRad);
    final sinG = math.sin(gmstRad);

    final xEcef = cosG * xEci + sinG * yEci;
    final yEcef = -sinG * xEci + cosG * yEci;
    final zEcef = zEci;

    final vxEcef = cosG * vxEci + sinG * vyEci + omegaEarth * yEcef;
    final vyEcef = -sinG * vxEci + cosG * vyEci - omegaEarth * xEcef;
    final vzEcef = vzEci;

    return [xEcef, yEcef, zEcef, vxEcef, vyEcef, vzEcef];
  }

  static double _greenwichMeanSiderealTimeRad(DateTime utc) {
    final jd = utc.millisecondsSinceEpoch / 86400000.0 + 2440587.5;
    final d = jd - 2451545.0;
    final gmstDeg = (280.46061837 + 360.98564736629 * d) % 360.0;
    return (gmstDeg < 0 ? gmstDeg + 360.0 : gmstDeg) * math.pi / 180.0;
  }

  static List<List<double>> _eulerNedToBodyMatrix(
      double headingDeg, double pitchDeg, double rollDeg) {
    final psi = headingDeg * math.pi / 180.0;
    final theta = pitchDeg * math.pi / 180.0;
    final phi = rollDeg * math.pi / 180.0;

    final cPsi = math.cos(psi), sPsi = math.sin(psi);
    final cTheta = math.cos(theta), sTheta = math.sin(theta);
    final cPhi = math.cos(phi), sPhi = math.sin(phi);

    return [
      [cTheta * cPsi, cTheta * sPsi, -sTheta],
      [sPhi * sTheta * cPsi - cPhi * sPsi, sPhi * sTheta * sPsi + cPhi * cPsi, sPhi * cTheta],
      [cPhi * sTheta * cPsi + sPhi * sPsi, cPhi * sTheta * sPsi - sPhi * cPsi, cPhi * cTheta],
    ];
  }

  static (bool, bool, String) _evaluateHelicopterMasking(double relAzDeg, double relElDeg) {
    if (relElDeg < 10.0) {
      return (true, false, 'Fuselage/Horizon Mask (<10°)');
    }
    if (relAzDeg >= 160.0 && relAzDeg <= 200.0 && relElDeg < 25.0) {
      return (true, false, 'Tail Boom / Empennage Mask');
    }
    if (relElDeg >= 60.0) {
      return (false, true, 'Main Rotor Blade Sweep (>=60°)');
    }
    return (false, false, 'Clear Line of Sight');
  }

  static double _round(double val, int decimals) {
    final mod = math.pow(10.0, decimals);
    return (val * mod).roundToDouble() / mod;
  }

  static String _embeddedFallbackTle(String constellation) {
    if (constellation.toLowerCase().contains('oneweb')) {
      return '''
ONEWEB-0008
1 44057U 19010A   26243.50000000  .00000100  00000-0  10000-4 0  9991
2 44057  87.4000 110.1200 0001800  75.4500 284.6700 13.10234000123451
ONEWEB-0010
1 44058U 19010B   26243.50000000  .00000100  00000-0  10000-4 0  9992
2 44058  87.4000 150.3400 0001800  78.6700 281.4500 13.10234000123452
ONEWEB-0011
1 44059U 19010C   26243.50000000  .00000100  00000-0  10000-4 0  9993
2 44059  87.4000 190.5600 0001800  81.8900 278.2300 13.10234000123453
ONEWEB-0012
1 44060U 19010D   26243.50000000  .00000100  00000-0  10000-4 0  9994
2 44060  87.4000 230.7800 0001800  85.1200 275.0100 13.10234000123454
''';
    } else if (constellation.toLowerCase().contains('iridium')) {
      return '''
IRIDIUM 100
1 41917U 17003A   26243.50000000  .00000050  00000-0  10000-4 0  9991
2 41917  86.3980 125.4520 0002100  92.1200 268.0100 14.34215000123451
IRIDIUM 102
1 41918U 17003B   26243.50000000  .00000050  00000-0  10000-4 0  9992
2 41918  86.3980 155.8910 0002100  95.3400 264.7800 14.34215000123452
''';
    } else if (constellation.toLowerCase().contains('gps')) {
      return '''
NAVSTAR 43 (USA 132)
1 24876U 97035A   26243.50000000  .00000010  00000-0  10000-4 0  9991
2 24876  55.4500 142.1200 0054000 210.1200 149.8800  2.00567000123451
NAVSTAR 45 (USA 145)
1 25933U 99055A   26243.50000000  .00000010  00000-0  10000-4 0  9992
2 25933  55.3200 202.4500 0061000 215.3400 144.6600  2.00567000123452
''';
    }
    return '''
STARLINK-1007
1 44713U 19074A   26243.50000000  .00001000  00000-0  10000-3 0  9991
2 44713  53.0540 120.1234 0001234  80.1234 280.1234 15.06412345123456
STARLINK-1008
1 44714U 19074B   26243.50000000  .00001000  00000-0  10000-3 0  9992
2 44714  53.0540 145.5432 0001234  85.5432 275.5432 15.06412345123456
''';
  }
}
