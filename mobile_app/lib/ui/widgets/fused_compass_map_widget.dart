import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:satcom_mobile_perf/data/services/flight_sensors_service.dart';
import 'package:satcom_mobile_perf/data/services/sgp4_orbital_service.dart';
import 'package:satcom_mobile_perf/domain/models/attitude_state.dart';

/// Unified 2D Cartographic Map + 360° Compass & Skyview Dome (HSI Overlay).
/// High-visibility map rendering underneath a transparent, high-contrast compass rose.
class FusedCompassMapWidget extends StatefulWidget {
  final AttitudeState attitude;
  final List<SatellitePosition> visibleSatellites;
  final List<SatelliteFootprint> footprints;
  final String constellation;
  final bool isBenchmarkRunning;
  final PhoneMountOrientation mountOrientation;
  final VoidCallback onToggleMountOrientation;
  final VoidCallback onCalibrateTare;
  final VoidCallback onResetTare;

  const FusedCompassMapWidget({
    super.key,
    required this.attitude,
    required this.visibleSatellites,
    required this.footprints,
    required this.constellation,
    required this.isBenchmarkRunning,
    required this.mountOrientation,
    required this.onToggleMountOrientation,
    required this.onCalibrateTare,
    required this.onResetTare,
  });

  @override
  State<FusedCompassMapWidget> createState() => _FusedCompassMapWidgetState();
}

class _FusedCompassMapWidgetState extends State<FusedCompassMapWidget> {
  int _zoom = 10;
  bool _followHelicopter = true;
  bool _showFootprints = false; // Disabled by default so map stays 100% clean; toggleable via globe button
  bool _showSkyDomeOverlay = true;
  double _panCenterLat = 43.4367;
  double _panCenterLon = 5.2150;
  final List<(double, double)> _gpsTrail = [];

  @override
  void initState() {
    super.initState();
    _panCenterLat = widget.attitude.lat;
    _panCenterLon = widget.attitude.lon;
  }

  @override
  void didUpdateWidget(covariant FusedCompassMapWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (_followHelicopter) {
      _panCenterLat = widget.attitude.lat;
      _panCenterLon = widget.attitude.lon;
    }
    if (_gpsTrail.isEmpty) {
      _gpsTrail.add((widget.attitude.lat, widget.attitude.lon));
    } else {
      final last = _gpsTrail.last;
      final dLat = (widget.attitude.lat - last.$1).abs();
      final dLon = (widget.attitude.lon - last.$2).abs();
      if (dLat > 0.0003 || dLon > 0.0003) {
        _gpsTrail.add((widget.attitude.lat, widget.attitude.lon));
        if (_gpsTrail.length > 300) {
          _gpsTrail.removeAt(0);
        }
      }
    }
  }

  void _onPanUpdate(DragUpdateDetails details) {
    setState(() {
      _followHelicopter = false;
      final worldSize = 256.0 * (1 << _zoom);
      final dLon = -details.delta.dx * 360.0 / worldSize;
      final latRad = _panCenterLat * math.pi / 180.0;
      final dLat = details.delta.dy * 360.0 * math.cos(latRad) / worldSize;
      _panCenterLon = ((_panCenterLon + dLon + 180.0) % 360.0) - 180.0;
      _panCenterLat = (_panCenterLat + dLat).clamp(-80.0, 80.0);
    });
  }

  @override
  Widget build(BuildContext context) {
    final att = widget.attitude;
    final primarySat = widget.visibleSatellites.isNotEmpty
        ? widget.visibleSatellites.first
        : null;

    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFF1E293B),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF334155), width: 1.2),
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        children: [
          // 1. High-Visibility OSM Raster Tiles Layer + Transparent Compass/Skyview Overlay
          Positioned.fill(
            child: GestureDetector(
              onPanUpdate: _onPanUpdate,
              child: LayoutBuilder(
                builder: (context, constraints) {
                  return Stack(
                    children: [
                      _buildOsmTileGrid(constraints.maxWidth, constraints.maxHeight),
                      CustomPaint(
                        size: Size(constraints.maxWidth, constraints.maxHeight),
                        painter: _FusedCompassMapPainter(
                          centerLat: _panCenterLat,
                          centerLon: _panCenterLon,
                          zoom: _zoom,
                          attitude: att,
                          visibleSatellites: widget.visibleSatellites,
                          footprints: widget.footprints,
                          gpsTrail: _gpsTrail,
                          showFootprints: _showFootprints,
                          showSkyDomeOverlay: _showSkyDomeOverlay,
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),

          // 2. Top-Left Attitude & Primary Satellite HUD Overlay
          Positioned(
            top: 8,
            left: 8,
            right: 8,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
                    decoration: BoxDecoration(
                      color: const Color(0xD90F172A),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: const Color(0xFF334155)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Wrap(
                          spacing: 8,
                          runSpacing: 2,
                          children: [
                            Text(
                              'HDG ${att.headingDeg.round() % 360}°',
                              style: const TextStyle(
                                color: Color(0xFF38BDF8),
                                fontWeight: FontWeight.bold,
                                fontSize: 12,
                              ),
                            ),
                            Text(
                              'P ${att.pitchDeg >= 0 ? "+" : ""}${att.pitchDeg.toStringAsFixed(1)}°  '
                              'R ${att.rollDeg >= 0 ? "+" : ""}${att.rollDeg.toStringAsFixed(1)}°',
                              style: const TextStyle(
                                color: Color(0xFFE2E8F0),
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            Text(
                              'GS ${att.groundSpeedKts.toStringAsFixed(0)} kt (${att.groundSpeedKmh.toStringAsFixed(0)} km/h)',
                              style: const TextStyle(
                                color: Color(0xFFFBBF24),
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            Text(
                              'Dérive ${att.crabAngleDeg.toStringAsFixed(0)}° • ${att.gLoadNormal.toStringAsFixed(2)}G',
                              style: const TextStyle(
                                color: Color(0xFFCBD5E1),
                                fontSize: 10,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 2),
                        Text(
                          primarySat != null
                              ? '🛰️ ${primarySat.name} (${widget.visibleSatellites.length} vis.) • '
                                'El ${primarySat.elevationDeg.toStringAsFixed(0)}° Az ${primarySat.azimuthDeg.toStringAsFixed(0)}° • '
                                '${primarySat.distanceKm.toStringAsFixed(0)} km • '
                                'FSPL ${primarySat.freeSpacePathLossDb.toStringAsFixed(1)} dB • '
                                '${primarySat.maskStatus}'
                              : '🛰️ ${widget.constellation} : Aucun satellite visible',
                          style: TextStyle(
                            color: primarySat == null
                                ? const Color(0xFF94A3B8)
                                : (primarySat.isMasked
                                    ? const Color(0xFFF87171)
                                    : (primarySat.inRotorZone
                                        ? const Color(0xFFFBBF24)
                                        : const Color(0xFF34D399))),
                            fontSize: 10.5,
                            fontWeight: FontWeight.w600,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 5),
                // Mount Orientation Toggle Button (Debout vs À plat)
                GestureDetector(
                  onTap: widget.onToggleMountOrientation,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 7),
                    decoration: BoxDecoration(
                      color: const Color(0xE60F172A),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: const Color(0xFFFBBF24)),
                    ),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          widget.mountOrientation == PhoneMountOrientation.upright
                              ? Icons.stay_current_portrait
                              : Icons.screen_rotation_alt,
                          color: const Color(0xFFFBBF24),
                          size: 15,
                        ),
                        const SizedBox(height: 1),
                        Text(
                          widget.mountOrientation.label,
                          style: const TextStyle(
                            color: Color(0xFFF8FAFC),
                            fontSize: 9.0,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 5),
                // Tare 0° Button (1-tap mounting angle calibration)
                GestureDetector(
                  onTap: widget.onCalibrateTare,
                  onLongPress: widget.onResetTare,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 7),
                    decoration: BoxDecoration(
                      color: const Color(0xE60F172A),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: const Color(0xFF38BDF8)),
                    ),
                    child: const Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.center_focus_strong, color: Color(0xFF38BDF8), size: 15),
                        SizedBox(height: 1),
                        Text(
                          'Tare 0°',
                          style: TextStyle(
                            color: Color(0xFFF8FAFC),
                            fontSize: 9.0,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),

          // 3. Bottom-Left GPS Readout
          Positioned(
            bottom: 8,
            left: 8,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: const Color(0xD90F172A),
                borderRadius: BorderRadius.circular(5),
                border: Border.all(color: const Color(0xFF334155)),
              ),
              child: Text(
                '📍 ${att.lat.toStringAsFixed(4)}°, ${att.lon.toStringAsFixed(4)}°  |  Alt ${att.altM.toStringAsFixed(0)} m  |  Zoom $_zoom',
                style: const TextStyle(
                  color: Color(0xFFF8FAFC),
                  fontSize: 10,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ),

          // 4. Right-Side Map & Overlay Controls (Zoom +/-, Follow, Footprints, SkyDome)
          Positioned(
            bottom: 8,
            right: 8,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _buildMiniMapBtn(
                  icon: Icons.radar,
                  tooltip: 'Afficher/Masquer Boussole Skyview',
                  active: _showSkyDomeOverlay,
                  onTap: () => setState(() => _showSkyDomeOverlay = !_showSkyDomeOverlay),
                ),
                const SizedBox(width: 4),
                _buildMiniMapBtn(
                  icon: Icons.public,
                  tooltip: 'Afficher/Masquer Empreintes Satellites',
                  active: _showFootprints,
                  onTap: () => setState(() => _showFootprints = !_showFootprints),
                ),
                const SizedBox(width: 4),
                _buildMiniMapBtn(
                  icon: Icons.my_location,
                  tooltip: 'Suivre Hélicoptère',
                  active: _followHelicopter,
                  onTap: () => setState(() {
                    _followHelicopter = true;
                    _panCenterLat = widget.attitude.lat;
                    _panCenterLon = widget.attitude.lon;
                  }),
                ),
                const SizedBox(width: 4),
                _buildMiniMapBtn(
                  icon: Icons.remove,
                  tooltip: 'Dézoomer',
                  onTap: () => setState(() => _zoom = (_zoom - 1).clamp(2, 17)),
                ),
                const SizedBox(width: 4),
                _buildMiniMapBtn(
                  icon: Icons.add,
                  tooltip: 'Zoomer',
                  onTap: () => setState(() => _zoom = (_zoom + 1).clamp(2, 17)),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMiniMapBtn({
    required IconData icon,
    required String tooltip,
    required VoidCallback onTap,
    bool active = false,
  }) {
    return InkWell(
      onTap: onTap,
      child: Container(
        width: 30,
        height: 30,
        decoration: BoxDecoration(
          color: active ? const Color(0xFF0284C7) : const Color(0xE60F172A),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: active ? const Color(0xFF38BDF8) : const Color(0xFF475569),
          ),
        ),
        child: Icon(icon, size: 16, color: Colors.white),
      ),
    );
  }

  /// Renders bright, clear OpenStreetMap tiles (slightly softened to 88% luminance
  /// so map details, roads, and coastlines are completely legible underneath the compass).
  Widget _buildOsmTileGrid(double width, double height) {
    final cPx = _latLonToWorldPx(_panCenterLat, _panCenterLon, _zoom);
    final cx = width / 2.0;
    final cy = height / 2.0;

    final minWorldX = cPx.$1 - cx;
    final maxWorldX = cPx.$1 + cx;
    final minWorldY = cPx.$2 - cy;
    final maxWorldY = cPx.$2 + cy;

    final nTiles = 1 << _zoom;
    final minTx = (minWorldX / 256.0).floor();
    final maxTx = (maxWorldX / 256.0).floor();
    final minTy = (minWorldY / 256.0).floor().clamp(0, nTiles - 1);
    final maxTy = (maxWorldY / 256.0).floor().clamp(0, nTiles - 1);

    final tiles = <Widget>[];
    for (int tx = minTx; tx <= maxTx; tx++) {
      final wrappedTx = ((tx % nTiles) + nTiles) % nTiles;
      for (int ty = minTy; ty <= maxTy; ty++) {
        final screenX = cx + (tx * 256.0 - cPx.$1);
        final screenY = cy + (ty * 256.0 - cPx.$2);
        final url = 'https://tile.openstreetmap.org/$_zoom/$wrappedTx/$ty.png';
        tiles.add(
          Positioned(
            left: screenX,
            top: screenY,
            width: 256,
            height: 256,
            child: ColorFiltered(
              colorFilter: const ColorFilter.matrix(<double>[
                0.85, 0, 0, 0, 0,
                0, 0.88, 0, 0, 0,
                0, 0, 0.92, 0, 0,
                0, 0, 0, 1.0, 0,
              ]),
              child: Image.network(
                url,
                fit: BoxFit.cover,
                headers: const {'User-Agent': 'SatComFlightBenchMobile/2.1'},
                errorBuilder: (_, _, _) => const SizedBox.shrink(),
              ),
            ),
          ),
        );
      }
    }
    return Stack(children: tiles);
  }

  static (double, double) _latLonToWorldPx(double lat, double lon, int zoom) {
    final w = 256.0 * (1 << zoom);
    final x = (lon + 180.0) / 360.0 * w;
    final clampedLat = lat.clamp(-85.0511, 85.0511);
    final latRad = clampedLat * math.pi / 180.0;
    final y = (1.0 - math.log(math.tan(math.pi / 4.0 + latRad / 2.0)) / math.pi) / 2.0 * w;
    return (x, y);
  }
}

class _FusedCompassMapPainter extends CustomPainter {
  final double centerLat;
  final double centerLon;
  final int zoom;
  final AttitudeState attitude;
  final List<SatellitePosition> visibleSatellites;
  final List<SatelliteFootprint> footprints;
  final List<(double, double)> gpsTrail;
  final bool showFootprints;
  final bool showSkyDomeOverlay;

  _FusedCompassMapPainter({
    required this.centerLat,
    required this.centerLon,
    required this.zoom,
    required this.attitude,
    required this.visibleSatellites,
    required this.footprints,
    required this.gpsTrail,
    required this.showFootprints,
    required this.showSkyDomeOverlay,
  });

  (double, double) _geoToScreen(double lat, double lon, Size size) {
    final w = 256.0 * (1 << zoom);
    final dLon = ((lon - centerLon + 540.0) % 360.0) - 180.0;
    final wx = (centerLon + dLon + 180.0) / 360.0 * w;
    final cxWorld = (centerLon + 180.0) / 360.0 * w;

    double toMercY(double l) {
      final r = l.clamp(-85.0511, 85.0511) * math.pi / 180.0;
      return (1.0 - math.log(math.tan(math.pi / 4.0 + r / 2.0)) / math.pi) / 2.0 * w;
    }

    final wy = toMercY(lat);
    final cyWorld = toMercY(centerLat);

    return (size.width / 2.0 + (wx - cxWorld), size.height / 2.0 + (wy - cyWorld));
  }

  @override
  void paint(Canvas canvas, Size size) {
    final acScreen = _geoToScreen(attitude.lat, attitude.lon, size);
    final acOffset = Offset(acScreen.$1, acScreen.$2);

    // 1. Draw Satellite Footprints on Map (limited to top 8 relevant satellites;
    //    only draw geodesic circle for the #1 primary satellite to prevent map clutter)
    if (showFootprints && footprints.isNotEmpty) {
      final primaryFpName = footprints.first.name;
      for (final fp in footprints) {
        final satScreen = _geoToScreen(fp.lat, fp.lon, size);
        final satOffset = Offset(satScreen.$1, satScreen.$2);
        final isPrimaryFp = fp.name == primaryFpName;

        if (isPrimaryFp) {
          final path = Path();
          const int nPts = 28;
          final lat0 = fp.lat * math.pi / 180.0;
          final lon0 = fp.lon * math.pi / 180.0;
          final psi = fp.psiDeg * math.pi / 180.0;
          final sinLat0 = math.sin(lat0), cosLat0 = math.cos(lat0);
          final sinPsi = math.sin(psi), cosPsi = math.cos(psi);

          for (int i = 0; i <= nPts; i++) {
            final alpha = 2.0 * math.pi * i / nPts;
            final sinLat = (sinLat0 * cosPsi + cosLat0 * sinPsi * math.cos(alpha)).clamp(-1.0, 1.0);
            final pLat = math.asin(sinLat) * 180.0 / math.pi;
            final dLon = math.atan2(
              math.sin(alpha) * sinPsi * cosLat0,
              cosPsi - sinLat0 * sinLat,
            );
            final pLon = ((lon0 + dLon) * 180.0 / math.pi + 540.0) % 360.0 - 180.0;
            final sPt = _geoToScreen(pLat, pLon, size);
            if (i == 0) {
              path.moveTo(sPt.$1, sPt.$2);
            } else {
              path.lineTo(sPt.$1, sPt.$2);
            }
          }
          path.close();

          canvas.drawPath(
            path,
            Paint()
              ..style = PaintingStyle.fill
              ..color = const Color(0x14059669),
          );
          canvas.drawPath(
            path,
            Paint()
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.4
              ..color = const Color(0x99059669),
          );
        }

        if (satOffset.dx >= -20 &&
            satOffset.dx <= size.width + 20 &&
            satOffset.dy >= -20 &&
            satOffset.dy <= size.height + 20) {
          if (isPrimaryFp) {
            canvas.drawLine(
              acOffset,
              satOffset,
              Paint()
                ..color = const Color(0x88059669)
                ..strokeWidth = 1.2,
            );
          }
          canvas.drawCircle(
            satOffset,
            isPrimaryFp ? 4.5 : 3.0,
            Paint()
              ..color = isPrimaryFp
                  ? const Color(0xFF059669)
                  : const Color(0xFF0284C7),
          );
        }
      }
    }

    // 2. Draw Flight GPS Breadcrumb Trail
    if (gpsTrail.length > 1) {
      final trailPath = Path();
      for (int i = 0; i < gpsTrail.length; i++) {
        final pt = _geoToScreen(gpsTrail[i].$1, gpsTrail[i].$2, size);
        if (i == 0) {
          trailPath.moveTo(pt.$1, pt.$2);
        } else {
          trailPath.lineTo(pt.$1, pt.$2);
        }
      }
      canvas.drawPath(
        trailPath,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.5
          ..color = const Color(0xFFEA580C),
      );
    }

    // 3. Fused 360° Compass Rose & Skyview Satellite Dome Centered on Helicopter
    // NO dark background fill so the underlying map remains 100% clear!
    final domeRadius = (math.min(size.width, size.height) * 0.37).clamp(85.0, 175.0);
    if (showSkyDomeOverlay) {
      _drawFusedCompassAndSkyDome(canvas, acOffset, domeRadius);
    }

    // 4. Draw Helicopter Icon at Center oriented by real Heading
    _drawHelicopterSymbol(canvas, acOffset, attitude.headingDeg, attitude.gpsTrackDeg);
  }

  void _drawFusedCompassAndSkyDome(Canvas canvas, Offset center, double rMax) {
    // Ultra-light 8% tint just to give subtle contrast without hiding map streets
    canvas.drawCircle(
      center,
      rMax,
      Paint()
        ..style = PaintingStyle.fill
        ..color = const Color(0x140F172A),
    );

    // Outer Horizon Compass Ring (0° Elevation) with dark halo for contrast over light maps
    canvas.drawCircle(
      center,
      rMax,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3.5
        ..color = const Color(0x880F172A),
    );
    canvas.drawCircle(
      center,
      rMax,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8
        ..color = const Color(0xFF0284C7),
    );

    // 30° Elevation Ring
    final r30 = rMax * (1.0 - 30.0 / 90.0);
    canvas.drawCircle(
      center,
      r30,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.2
        ..color = const Color(0x880F172A),
    );

    // 60° Main Rotor Blade Sweep Zone
    final r60 = rMax * (1.0 - 60.0 / 90.0);
    canvas.drawCircle(
      center,
      r60,
      Paint()
        ..style = PaintingStyle.fill
        ..color = const Color(0x1AF59E0B),
    );
    canvas.drawCircle(
      center,
      r60,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4
        ..color = const Color(0xFFD97706),
    );

    // Tail Boom Obstruction Sector (160°..200° relative to helicopter nose)
    final tailAzRad = ((attitude.headingDeg + 180.0 - 90.0) * math.pi / 180.0);
    const tailSpanRad = 40.0 * math.pi / 180.0;
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: rMax),
      tailAzRad - tailSpanRad / 2.0,
      tailSpanRad,
      true,
      Paint()
        ..style = PaintingStyle.fill
        ..color = const Color(0x26EF4444),
    );

    // Compass Degree Ticks & Cardinal Labels (North-Up Reference)
    for (int deg = 0; deg < 360; deg += 10) {
      final rad = (deg - 90) * math.pi / 180.0;
      final isMajor = deg % 30 == 0;
      final innerR = rMax - (isMajor ? 9.0 : 4.5);
      final p1 = Offset(center.dx + innerR * math.cos(rad), center.dy + innerR * math.sin(rad));
      final p2 = Offset(center.dx + rMax * math.cos(rad), center.dy + rMax * math.sin(rad));
      canvas.drawLine(
        p1,
        p2,
        Paint()
          ..color = isMajor ? const Color(0xEE0F172A) : const Color(0x880F172A)
          ..strokeWidth = isMajor ? 2.0 : 1.0,
      );
    }

    _drawHaloText(canvas, 'N', Offset(center.dx, center.dy - rMax - 11),
        color: const Color(0xFF38BDF8), fontSize: 12);
    _drawHaloText(canvas, 'E', Offset(center.dx + rMax + 11, center.dy),
        color: Colors.white, fontSize: 11);
    _drawHaloText(canvas, 'S', Offset(center.dx, center.dy + rMax + 11),
        color: Colors.white, fontSize: 11);
    _drawHaloText(canvas, 'W', Offset(center.dx - rMax - 11, center.dy),
        color: Colors.white, fontSize: 11);

    // Heading Line (Aircraft Nose Vector to Compass Rim)
    final hdgRad = (attitude.headingDeg - 90.0) * math.pi / 180.0;
    final hdgTip = Offset(
      center.dx + rMax * math.cos(hdgRad),
      center.dy + rMax * math.sin(hdgRad),
    );
    canvas.drawLine(
      center,
      hdgTip,
      Paint()
        ..color = const Color(0xFF0284C7)
        ..strokeWidth = 2.0,
    );

    // Plot Visible Satellites in Skyview Dome (Azimuth / Elevation)
    final primaryName = visibleSatellites.isNotEmpty ? visibleSatellites.first.name : '';
    for (final sat in visibleSatellites) {
      final rSat = rMax * (1.0 - (sat.elevationDeg.clamp(0.0, 90.0) / 90.0));
      final azRad = (sat.azimuthDeg - 90.0) * math.pi / 180.0;
      final satPt = Offset(
        center.dx + rSat * math.cos(azRad),
        center.dy + rSat * math.sin(azRad),
      );

      final isPrimary = sat.name == primaryName;
      final Color satColor = sat.isMasked
          ? const Color(0xFFDC2626)
          : (sat.inRotorZone ? const Color(0xFFD97706) : const Color(0xFF059669));

      if (isPrimary) {
        canvas.drawLine(
          center,
          satPt,
          Paint()
            ..color = const Color(0xFF059669)
            ..strokeWidth = 2.4,
        );
      }

      canvas.drawCircle(
        satPt,
        isPrimary ? 6.5 : 4.5,
        Paint()..color = satColor,
      );
      canvas.drawCircle(
        satPt,
        isPrimary ? 6.5 : 4.5,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.5
          ..color = Colors.white,
      );

      if (isPrimary || visibleSatellites.length <= 8) {
        final shortName = sat.name.replaceAll('STARLINK-', 'SL-').replaceAll('ONEWEB-', 'OW-');
        _drawHaloText(
          canvas,
          '$shortName (${sat.elevationDeg.round()}°)',
          Offset(satPt.dx + 8, satPt.dy - 7),
          color: Colors.white,
          fontSize: isPrimary ? 10.0 : 8.5,
          alignLeft: true,
        );
      }
    }
  }

  void _drawHelicopterSymbol(
      Canvas canvas, Offset center, double headingDeg, double gpsTrackDeg) {
    if (attitude.groundSpeedKmh > 3.0) {
      final trkRad = (gpsTrackDeg - 90.0) * math.pi / 180.0;
      final trkEnd = Offset(
        center.dx + 42.0 * math.cos(trkRad),
        center.dy + 42.0 * math.sin(trkRad),
      );
      canvas.drawLine(
        center,
        trkEnd,
        Paint()
          ..color = const Color(0xFFEA580C)
          ..strokeWidth = 2.2,
      );
    }

    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(headingDeg * math.pi / 180.0);

    canvas.drawCircle(
      Offset.zero,
      18,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4
        ..color = const Color(0xFF0F172A),
    );

    final body = Path()
      ..moveTo(0, -15)
      ..lineTo(4.5, -6)
      ..lineTo(3.5, 6)
      ..lineTo(1.2, 18)
      ..lineTo(4.0, 20)
      ..lineTo(0, 22)
      ..lineTo(-4.0, 20)
      ..lineTo(-1.2, 18)
      ..lineTo(-3.5, 6)
      ..lineTo(-4.5, -6)
      ..close();

    canvas.drawPath(body, Paint()..color = const Color(0xFF0284C7));
    canvas.drawPath(
      body,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4
        ..color = Colors.white,
    );

    final bladePaint = Paint()
      ..color = const Color(0xFF0F172A)
      ..strokeWidth = 1.8;
    canvas.drawLine(const Offset(-16, 0), const Offset(16, 0), bladePaint);
    canvas.drawLine(const Offset(0, -16), const Offset(0, 16), bladePaint);

    canvas.drawCircle(
      const Offset(0, -1),
      2.5,
      Paint()..color = const Color(0xFFFACC15),
    );

    canvas.restore();
  }

  /// Draws text with a dark pill background halo so it is always legible over bright map streets.
  void _drawHaloText(
    Canvas canvas,
    String text,
    Offset pos, {
    Color color = Colors.white,
    double fontSize = 10,
    bool alignLeft = false,
  }) {
    final tp = TextPainter(
      text: TextSpan(
        text: text,
        style: TextStyle(
          color: color,
          fontSize: fontSize,
          fontWeight: FontWeight.bold,
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();

    final offset = alignLeft
        ? Offset(pos.dx, pos.dy - tp.height / 2)
        : Offset(pos.dx - tp.width / 2, pos.dy - tp.height / 2);

    final bgRect = RRect.fromRectAndRadius(
      Rect.fromLTWH(offset.dx - 3, offset.dy - 1, tp.width + 6, tp.height + 2),
      const Radius.circular(3),
    );
    canvas.drawRRect(bgRect, Paint()..color = const Color(0xB80F172A));
    tp.paint(canvas, offset);
  }

  @override
  bool shouldRepaint(covariant _FusedCompassMapPainter oldDelegate) => true;
}
