"""
Fused 2D Cartographic Map & 360° Compass Skyview Dome (HSI Overlay) Widget
Combines:
- Bright, high-visibility OpenStreetMap (OSM) raster tiles (up to zoom 19) + offline vector continents
- Geodesic satellite ground coverage footprints & sub-satellite points
- Live GPS breadcrumb flight trail
- Transparent, high-contrast 360° Compass Rose & Skyview Satellite Dome centered on the helicopter
  (with dark-haloed labels, 30° & 60° Main Rotor sweep rings, Tail Boom masking cone,
  visible satellites in Azimuth/Elevation, and link beam to the primary serving satellite).
"""

import math
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame
)
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, Slot, QTimer
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QPolygonF
)

from assets.world_map_data import CONTINENTS_POLYGONS
from core.tile_manager import TileManager
from core.i18n import t, register_language_listener


def get_geodesic_circle_points(lat0_deg: float, lon0_deg: float, psi_deg: float, num_points: int = 32) -> list[tuple[float, float]]:
    lat0 = math.radians(lat0_deg)
    lon0 = math.radians(lon0_deg)
    psi = math.radians(psi_deg)
    sin_lat0 = math.sin(lat0)
    cos_lat0 = math.cos(lat0)
    cos_psi = math.cos(psi)
    sin_psi = math.sin(psi)

    points = []
    for i in range(num_points):
        alpha = 2.0 * math.pi * i / num_points
        sin_alpha = math.sin(alpha)
        cos_alpha = math.cos(alpha)

        sin_lat = sin_lat0 * cos_psi + cos_lat0 * sin_psi * cos_alpha
        sin_lat = max(-1.0, min(1.0, sin_lat))
        lat = math.asin(sin_lat)

        dlon = math.atan2(sin_alpha * sin_psi * cos_lat0, cos_psi - sin_lat0 * sin_lat)
        lon = lon0 + dlon

        lon_deg = (math.degrees(lon) + 180.0) % 360.0 - 180.0
        lat_deg = math.degrees(lat)
        points.append((lon_deg, lat_deg))
    return points


class FootprintMapCanvas(QWidget):
    zoom_changed = Signal(int)

    def __init__(self, tile_manager: TileManager, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)

        self.tile_manager = tile_manager
        self.tile_manager.tile_ready.connect(self._on_tile_ready)

        # Telemetry, Satellites & Footprints state
        self.obs_lat: float = 43.4367
        self.obs_lon: float = 5.2150
        self.obs_alt_m: float = 30.0
        self.heading_deg: float = 0.0
        self.pitch_deg: float = 0.0
        self.roll_deg: float = 0.0
        self.ground_speed_kmh: float = 0.0
        self.gps_track_deg: float = 0.0
        self.crab_angle_deg: float = 0.0

        self.visible_satellites: list[dict] = []
        self.footprints: list[dict] = []
        self.gps_trail: list[tuple[float, float]] = []
        self.constellation_name: str = "Starlink"

        self.show_footprints: bool = False  # Clean map by default; toggleable via Footprints button
        self.show_sky_dome: bool = True
        self.follow_aircraft: bool = True
        self.is_dark_theme: bool = True
        self.night_filter: bool = False  # Bright map by default so map is clearly visible under compass

        # Web Mercator state (OSM standard tiles, up to zoom 19)
        self.center_lon: float = 5.2150
        self.center_lat: float = 43.4367
        self.zoom: int = 10

        self._dragging: bool = False
        self._last_mouse_pos: QPointF = None

        self._prefetch_timer = QTimer(self)
        self._prefetch_timer.setSingleShot(True)
        self._prefetch_timer.timeout.connect(self._run_prefetch)
        self._initialized_prefetch: bool = False

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule_prefetch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.schedule_prefetch()

    def schedule_prefetch(self):
        self._prefetch_timer.start(250)

    def _run_prefetch(self):
        w = self.width()
        h = self.height()
        if w <= 10 or h <= 10:
            return

        c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)
        v_min_x = c_px - w / 2.0
        v_max_x = c_px + w / 2.0
        v_min_y = c_py - h / 2.0
        v_max_y = c_py + h / 2.0
        n_tiles = 2 ** self.zoom

        vis_tiles = set()
        for tx in range(int(math.floor(v_min_x / 256.0)), int(math.floor(v_max_x / 256.0)) + 1):
            for ty in range(max(0, int(math.floor(v_min_y / 256.0))), min(n_tiles - 1, int(math.floor(v_max_y / 256.0))) + 1):
                vis_tiles.add((self.zoom, tx % n_tiles, ty))

        ext_min_x = c_px - 1.5 * w
        ext_max_x = c_px + 1.5 * w
        ext_min_y = c_py - 1.5 * h
        ext_max_y = c_py + 1.5 * h

        same_z_list = []
        for tx in range(int(math.floor(ext_min_x / 256.0)), int(math.floor(ext_max_x / 256.0)) + 1):
            for ty in range(max(0, int(math.floor(ext_min_y / 256.0))), min(n_tiles - 1, int(math.floor(ext_max_y / 256.0))) + 1):
                tile_key = (self.zoom, tx % n_tiles, ty)
                if tile_key not in vis_tiles:
                    tile_cx = tx * 256.0 + 128.0
                    tile_cy = ty * 256.0 + 128.0
                    dist_sq = (tile_cx - c_px) ** 2 + (tile_cy - c_py) ** 2
                    same_z_list.append((dist_sq, tile_key))

        same_z_list.sort(key=lambda item: item[0])
        same_z_tiles = [item[1] for item in same_z_list]
        self.tile_manager.prefetch_tiles("osm", same_z_tiles, [], [])

    @Slot(str, int, int, int)
    def _on_tile_ready(self, style: str, z: int, x: int, y: int):
        if z == self.zoom:
            self.update()

    def set_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        self.update()

    def toggle_night_filter(self) -> bool:
        self.night_filter = not self.night_filter
        self.update()
        return self.night_filter

    def toggle_sky_dome(self) -> bool:
        self.show_sky_dome = not self.show_sky_dome
        self.update()
        return self.show_sky_dome

    def update_data(self,
                    footprints: list[dict],
                    obs_lat: float,
                    obs_lon: float,
                    obs_alt_m: float,
                    heading_deg: float,
                    constellation_name: str = "",
                    visible_satellites: list[dict] = None,
                    pitch_deg: float = 0.0,
                    roll_deg: float = 0.0,
                    ground_speed_kmh: float = 0.0,
                    gps_track_deg: float = 0.0,
                    crab_angle_deg: float = 0.0):
        self.footprints = footprints
        self.obs_lat = obs_lat
        self.obs_lon = obs_lon
        self.obs_alt_m = obs_alt_m
        self.heading_deg = heading_deg
        self.pitch_deg = pitch_deg
        self.roll_deg = roll_deg
        self.ground_speed_kmh = ground_speed_kmh
        self.gps_track_deg = gps_track_deg
        self.crab_angle_deg = crab_angle_deg

        if visible_satellites is not None:
            self.visible_satellites = visible_satellites
        if constellation_name:
            self.constellation_name = constellation_name

        if self.follow_aircraft:
            self.center_lat = obs_lat
            self.center_lon = obs_lon

        if not self.gps_trail:
            self.gps_trail.append((obs_lat, obs_lon))
        else:
            last_lat, last_lon = self.gps_trail[-1]
            if abs(obs_lat - last_lat) > 0.0003 or abs(obs_lon - last_lon) > 0.0003:
                self.gps_trail.append((obs_lat, obs_lon))
                if len(self.gps_trail) > 300:
                    self.gps_trail.pop(0)

        if not self._initialized_prefetch:
            self._initialized_prefetch = True
            self.schedule_prefetch()
        self.update()

    def zoom_in(self):
        if self.zoom < 19:
            self.zoom += 1
            self.zoom_changed.emit(self.zoom)
            self.schedule_prefetch()
            self.update()

    def zoom_out(self):
        if self.zoom > 1:
            self.zoom -= 1
            self.zoom_changed.emit(self.zoom)
            self.schedule_prefetch()
            self.update()

    def center_on_aircraft(self):
        self.follow_aircraft = True
        self.center_lon = self.obs_lon
        self.center_lat = self.obs_lat
        if self.zoom < 8:
            self.zoom = 10
        self.zoom_changed.emit(self.zoom)
        self.schedule_prefetch()
        self.update()

    def reset_world_view(self):
        self.follow_aircraft = False
        self.center_lon = 0.0
        self.center_lat = 20.0
        self.zoom = 2
        self.zoom_changed.emit(self.zoom)
        self.schedule_prefetch()
        self.update()

    def toggle_footprints(self) -> bool:
        self.show_footprints = not self.show_footprints
        self.update()
        return self.show_footprints

    def latlon_to_world_px(self, lat: float, lon: float, z: int) -> tuple[float, float]:
        w = 256.0 * (2.0 ** z)
        dlon = (lon - self.center_lon + 180.0) % 360.0 - 180.0
        x = (self.center_lon + dlon + 180.0) / 360.0 * w

        lat_clamped = max(-85.0511, min(85.0511, lat))
        lat_rad = math.radians(lat_clamped)
        y = (1.0 - math.log(math.tan(math.pi / 4.0 + lat_rad / 2.0)) / math.pi) / 2.0 * w
        return x, y

    def world_px_to_latlon(self, px: float, py: float, z: int) -> tuple[float, float]:
        w = 256.0 * (2.0 ** z)
        lon = (px / w) * 360.0 - 180.0
        lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * py / w)))
        lat = math.degrees(lat_rad)
        return lat, lon

    def geo_to_screen(self, lon: float, lat: float) -> tuple[float, float]:
        cx_screen = self.width() / 2.0
        cy_screen = self.height() / 2.0

        w_px, w_py = self.latlon_to_world_px(lat, lon, self.zoom)
        c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)

        sx = cx_screen + (w_px - c_px)
        sy = cy_screen + (w_py - c_py)
        return sx, sy

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self.follow_aircraft = False
            self._last_mouse_pos = event.position()

    def mouseMoveEvent(self, event):
        if self._dragging and self._last_mouse_pos:
            delta = event.position() - self._last_mouse_pos
            self._last_mouse_pos = event.position()

            c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)
            new_px = c_px - delta.x()
            new_py = c_py - delta.y()

            new_lat, new_lon = self.world_px_to_latlon(new_px, new_py, self.zoom)
            self.center_lon = (new_lon + 180.0) % 360.0 - 180.0
            self.center_lat = max(-82.0, min(82.0, new_lat))
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = False
            self._last_mouse_pos = None
            self.schedule_prefetch()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return
        if delta > 0 and self.zoom < 19:
            self.zoom += 1
        elif delta < 0 and self.zoom > 1:
            self.zoom -= 1
        self.zoom_changed.emit(self.zoom)
        self.schedule_prefetch()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        ocean_color = QColor(15, 23, 42) if self.is_dark_theme else QColor(224, 242, 254)
        land_color = QColor(30, 41, 59) if self.is_dark_theme else QColor(241, 245, 249)
        coast_color = QColor(71, 85, 105) if self.is_dark_theme else QColor(148, 163, 184)

        # 1. Fill Base Ocean & Offline Vector Continents
        painter.fillRect(self.rect(), ocean_color)
        painter.setBrush(QBrush(land_color))
        painter.setPen(QPen(coast_color, 1))
        for _, poly_pts in CONTINENTS_POLYGONS.items():
            screen_poly = QPolygonF()
            for lon, lat in poly_pts:
                sx, sy = self.geo_to_screen(lon, lat)
                screen_poly.append(QPointF(sx, sy))
            painter.drawPolygon(screen_poly)

        # 2. Draw Bright OpenStreetMap Standard Tiles
        c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)
        cx_screen = w / 2.0
        cy_screen = h / 2.0

        min_world_x = c_px - cx_screen
        max_world_x = c_px + cx_screen
        min_world_y = c_py - cy_screen
        max_world_y = c_py + cy_screen

        num_tiles_axis = 2 ** self.zoom
        min_tile_x = int(math.floor(min_world_x / 256.0))
        max_tile_x = int(math.floor(max_world_x / 256.0))
        min_tile_y = max(0, int(math.floor(min_world_y / 256.0)))
        max_tile_y = min(num_tiles_axis - 1, int(math.floor(max_world_y / 256.0)))

        for tx in range(min_tile_x, max_tile_x + 1):
            wrapped_tx = tx % num_tiles_axis
            for ty in range(min_tile_y, max_tile_y + 1):
                screen_tx = cx_screen + (tx * 256.0 - c_px)
                screen_ty = cy_screen + (ty * 256.0 - c_py)

                pixmap = self.tile_manager.get_tile("osm", self.zoom, wrapped_tx, ty)
                if pixmap:
                    painter.drawPixmap(int(screen_tx), int(screen_ty), pixmap)
                    if self.night_filter:
                        # Subtle 18% tint only when night filter is explicitly toggled
                        painter.fillRect(int(screen_tx), int(screen_ty), 256, 256, QColor(15, 23, 42, 45))

        ac_x, ac_y = self.geo_to_screen(self.obs_lon, self.obs_lat)

        # 3. Draw Satellite Footprints (only draw geodesic circle for #1 primary satellite to avoid map clutter)
        covering_sats = []
        if self.show_footprints and self.footprints:
            primary_fp_name = self.footprints[0]["name"]
            for sat in self.footprints:
                lat = sat["lat"]
                lon = sat["lon"]
                psi_deg = sat["psi_deg"]
                covers = sat.get("covers_observer", False)
                is_primary_fp = (sat["name"] == primary_fp_name)
                if covers:
                    covering_sats.append(sat)

                if is_primary_fp:
                    circle_pts = get_geodesic_circle_points(lat, lon, psi_deg, num_points=32)
                    segments = [[]]
                    prev_lon = None
                    for c_lon, c_lat in circle_pts:
                        if prev_lon is not None and abs(c_lon - prev_lon) > 180.0:
                            segments.append([])
                        sx, sy = self.geo_to_screen(c_lon, c_lat)
                        segments[-1].append(QPointF(sx, sy))
                        prev_lon = c_lon

                    painter.setBrush(QBrush(QColor(5, 150, 105, 22)))
                    painter.setPen(QPen(QColor(5, 150, 105, 160), 1.4))

                    for seg in segments:
                        if len(seg) >= 3:
                            painter.drawPolygon(QPolygonF(seg))

                sx, sy = self.geo_to_screen(lon, lat)
                if -20 <= sx <= w + 20 and -20 <= sy <= h + 20:
                    painter.setBrush(QBrush(QColor(5, 150, 105) if is_primary_fp else QColor(2, 132, 199)))
                    painter.setPen(QPen(Qt.white, 1.0))
                    painter.drawEllipse(QPointF(sx, sy), 4.5 if is_primary_fp else 3.0, 4.5 if is_primary_fp else 3.0)

        # 4. Draw GPS Breadcrumb Trail
        if len(self.gps_trail) > 1:
            trail_path = QPainterPath()
            for idx, (t_lat, t_lon) in enumerate(self.gps_trail):
                tx, ty = self.geo_to_screen(t_lon, t_lat)
                if idx == 0:
                    trail_path.moveTo(tx, ty)
                else:
                    trail_path.lineTo(tx, ty)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(234, 88, 12), 2.5))
            painter.drawPath(trail_path)

        # 5. Fused 360° Compass Rose & Skyview Satellite Dome Centered on Helicopter
        #    Transparent interior so map streets remain 100% visible underneath!
        if self.show_sky_dome:
            dome_r = max(90.0, min(195.0, min(w, h) * 0.37))
            self._draw_fused_compass_and_skydome(painter, ac_x, ac_y, dome_r)

        # 6. Draw Helicopter Icon at Center oriented by real Heading
        self._draw_helicopter_symbol(painter, ac_x, ac_y)

        # 7. Top-Left Attitude & Primary Satellite HUD Overlay
        self._draw_top_hud_overlay(painter, w)

        # 8. Bottom-Left GPS & Footprint Status Bar
        leg_rect = QRectF(10, h - 30, min(480, w - 20), 22)
        painter.setBrush(QBrush(QColor(15, 23, 42, 215)))
        painter.setPen(QPen(QColor(51, 65, 85), 1))
        painter.drawRoundedRect(leg_rect, 4, 4)

        painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
        painter.setPen(QColor(248, 250, 252))
        pos_txt = (
            f"📍 {self.obs_lat:.4f}°, {self.obs_lon:.4f}° | Alt {int(self.obs_alt_m)} m | "
            f"Zoom {self.zoom}/19 | Sats visibles : {len(self.visible_satellites)}"
        )
        painter.drawText(leg_rect, Qt.AlignCenter, pos_txt)

    def _draw_fused_compass_and_skydome(self, painter: QPainter, cx: float, cy: float, r_max: float):
        # Ultra-light 7% tint so compass ring stands out without darkening the map
        painter.setBrush(QBrush(QColor(15, 23, 42, 18)))
        painter.setPen(QPen(QColor(15, 23, 42, 150), 3.5))
        painter.drawEllipse(QPointF(cx, cy), r_max, r_max)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(2, 132, 199), 1.8))
        painter.drawEllipse(QPointF(cx, cy), r_max, r_max)

        # 30° Elevation Ring
        r_30 = r_max * (1.0 - 30.0 / 90.0)
        painter.setPen(QPen(QColor(15, 23, 42, 140), 1.2, Qt.DashLine))
        painter.drawEllipse(QPointF(cx, cy), r_30, r_30)

        # 60° Main Rotor Blade Sweep Zone
        r_60 = r_max * (1.0 - 60.0 / 90.0)
        painter.setBrush(QBrush(QColor(245, 158, 11, 26)))
        painter.setPen(QPen(QColor(217, 119, 6), 1.4, Qt.DotLine))
        painter.drawEllipse(QPointF(cx, cy), r_60, r_60)

        # Tail Boom Obstruction Sector (160°..200° relative to helicopter nose)
        tail_center_az = (self.heading_deg + 180.0) % 360.0
        span_deg = 40.0
        start_angle = (90.0 - (tail_center_az + span_deg / 2.0)) * 16.0
        painter.setBrush(QBrush(QColor(239, 68, 68, 38)))
        painter.setPen(QPen(QColor(220, 38, 38, 120), 1, Qt.DashLine))
        painter.drawPie(QRectF(cx - r_max, cy - r_max, r_max * 2, r_max * 2), int(start_angle), int(span_deg * 16))

        # Compass Degree Ticks (every 10° / 30°)
        for deg in range(0, 360, 10):
            rad = math.radians(deg - 90)
            is_major = (deg % 30 == 0)
            inner_r = r_max - (9.0 if is_major else 4.5)
            p1 = QPointF(cx + inner_r * math.cos(rad), cy + inner_r * math.sin(rad))
            p2 = QPointF(cx + r_max * math.cos(rad), cy + r_max * math.sin(rad))
            painter.setPen(QPen(QColor(15, 23, 42, 230 if is_major else 140), 2.0 if is_major else 1.0))
            painter.drawLine(p1, p2)

        # Cardinal Labels with dark contrast halo
        self._draw_halo_text(painter, "N", cx, cy - r_max - 11, QColor(56, 189, 248), 9)
        self._draw_halo_text(painter, "E", cx + r_max + 11, cy, QColor(255, 255, 255), 8)
        self._draw_halo_text(painter, "S", cx, cy + r_max + 11, QColor(255, 255, 255), 8)
        self._draw_halo_text(painter, "W", cx - r_max - 11, cy, QColor(255, 255, 255), 8)

        # Heading Vector Line to Rim
        hdg_rad = math.radians(self.heading_deg - 90)
        painter.setPen(QPen(QColor(2, 132, 199), 2.0))
        painter.drawLine(
            QPointF(cx, cy),
            QPointF(cx + r_max * math.cos(hdg_rad), cy + r_max * math.sin(hdg_rad))
        )

        # Plot Visible Satellites in Skyview Dome (Azimuth / Elevation)
        primary_name = self.visible_satellites[0]["name"] if self.visible_satellites else ""
        for sat in self.visible_satellites:
            el = max(0.0, min(90.0, float(sat.get("elevation_deg", 0.0))))
            az = float(sat.get("azimuth_deg", 0.0))
            r_sat = r_max * (1.0 - el / 90.0)
            rad_sat = math.radians(az - 90)
            sx = cx + r_sat * math.cos(rad_sat)
            sy = cy + r_sat * math.sin(rad_sat)

            is_primary = (sat["name"] == primary_name)
            is_masked = sat.get("is_masked", False)
            in_rotor = sat.get("in_rotor_zone", el >= 60.0)

            if is_masked:
                sat_col = QColor(220, 38, 38)
            elif in_rotor:
                sat_col = QColor(217, 119, 6)
            else:
                sat_col = QColor(5, 150, 105)

            if is_primary:
                painter.setPen(QPen(QColor(5, 150, 105), 2.4))
                painter.drawLine(QPointF(cx, cy), QPointF(sx, sy))

            dot_r = 6.5 if is_primary else 4.5
            painter.setBrush(QBrush(sat_col))
            painter.setPen(QPen(Qt.white, 1.5))
            painter.drawEllipse(QPointF(sx, sy), dot_r, dot_r)

            if is_primary or len(self.visible_satellites) <= 10:
                short_name = sat["name"].replace("STARLINK-", "SL-").replace("ONEWEB-", "OW-")
                self._draw_halo_text(
                    painter,
                    f"{short_name} ({el:.0f}°)",
                    sx + 8,
                    sy,
                    QColor(255, 255, 255),
                    8 if is_primary else 7,
                    align_left=True
                )

    def _draw_helicopter_symbol(self, painter: QPainter, cx: float, cy: float):
        # GPS Track vector when moving
        if self.ground_speed_kmh > 3.0:
            trk_rad = math.radians(self.gps_track_deg - 90)
            painter.setPen(QPen(QColor(234, 88, 12), 2.2))
            painter.drawLine(
                QPointF(cx, cy),
                QPointF(cx + 42.0 * math.cos(trk_rad), cy + 42.0 * math.sin(trk_rad))
            )

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.heading_deg)

        painter.setPen(QPen(QColor(15, 23, 42), 1.4, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(0, 0), 18, 18)

        path = QPainterPath()
        path.moveTo(0, -15)
        path.lineTo(4.5, -6)
        path.lineTo(3.5, 6)
        path.lineTo(1.2, 18)
        path.lineTo(4.0, 20)
        path.lineTo(0, 22)
        path.lineTo(-4.0, 20)
        path.lineTo(-1.2, 18)
        path.lineTo(-3.5, 6)
        path.lineTo(-4.5, -6)
        path.closeSubpath()

        painter.setBrush(QBrush(QColor(2, 132, 199)))
        painter.setPen(QPen(Qt.white, 1.4))
        painter.drawPath(path)

        painter.setPen(QPen(QColor(15, 23, 42), 1.8))
        painter.drawLine(-16, 0, 16, 0)
        painter.drawLine(0, -16, 0, 16)

        painter.setBrush(QBrush(QColor(250, 204, 21)))
        painter.setPen(QPen(Qt.black, 1))
        painter.drawEllipse(QPointF(0, -1), 2.5, 2.5)

        painter.restore()

    def _draw_top_hud_overlay(self, painter: QPainter, w: float):
        hud_rect = QRectF(10, 8, min(560, w - 20), 42)
        painter.setBrush(QBrush(QColor(15, 23, 42, 220)))
        painter.setPen(QPen(QColor(51, 65, 85), 1))
        painter.drawRoundedRect(hud_rect, 6, 6)

        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        painter.setPen(QColor(56, 189, 248))
        gs_kts = self.ground_speed_kmh / 1.852
        line1 = (
            f"HDG {int(round(self.heading_deg)) % 360:03d}°   |   "
            f"P {self.pitch_deg:+.1f}°  R {self.roll_deg:+.1f}°   |   "
            f"GS {gs_kts:.0f} kt ({self.ground_speed_kmh:.0f} km/h)   |   "
            f"Dérive {self.crab_angle_deg:.0f}°"
        )
        painter.drawText(QRectF(18, 11, hud_rect.width() - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, line1)

        p_sat = self.visible_satellites[0] if self.visible_satellites else None
        painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
        if p_sat:
            if p_sat.get("is_masked"):
                painter.setPen(QColor(248, 113, 113))
            elif p_sat.get("in_rotor_zone"):
                painter.setPen(QColor(251, 191, 36))
            else:
                painter.setPen(QColor(52, 211, 153))
            fspl = p_sat.get("fspl_db", 0.0)
            doppler = p_sat.get("doppler_shift_hz", 0.0)
            line2 = (
                f"🛰️ {p_sat['name']} ({len(self.visible_satellites)} vis.) • "
                f"El {p_sat['elevation_deg']:.0f}° Az {p_sat['azimuth_deg']:.0f}° • "
                f"{p_sat['distance_km']:.0f} km • FSPL {fspl:.1f} dB • "
                f"Doppler {doppler/1000.0:+.1f} kHz • {p_sat['mask_status']}"
            )
        else:
            painter.setPen(QColor(148, 163, 184))
            line2 = f"🛰️ {self.constellation_name} : Aucun satellite visible"
        painter.drawText(QRectF(18, 28, hud_rect.width() - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, line2)

    @staticmethod
    def _draw_halo_text(painter: QPainter, text: str, x: float, y: float,
                        color: QColor, font_size: int = 8, align_left: bool = False):
        font = QFont("Segoe UI", font_size, QFont.Bold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()

        rx = x if align_left else (x - tw / 2.0)
        ry = y - th / 2.0
        bg_rect = QRectF(rx - 3, ry - 1, tw + 6, th + 2)
        painter.setBrush(QBrush(QColor(15, 23, 42, 185)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(bg_rect, 3, 3)

        painter.setPen(color)
        painter.drawText(QRectF(rx, ry, tw, th), Qt.AlignCenter, text)


class FootprintMapWidget(QWidget):
    """
    Unified 2D Map + 360° Compass & Skyview Dome (HSI Overlay) container.
    """
    tare_requested = Signal()

    def __init__(self, tile_manager: TileManager = None, parent=None):
        super().__init__(parent)
        self.tile_manager = tile_manager if tile_manager is not None else TileManager()

        self._cached_footprints: list[dict] = []
        self._cached_c_name: str = "Starlink"
        self._cached_status_tag: str = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Control & HUD Bar
        self.hud_bar = QFrame()
        self.hud_bar.setStyleSheet("background: #0f172a; border-bottom: 1px solid #334155; padding: 4px;")
        hud_layout = QHBoxLayout(self.hud_bar)
        hud_layout.setContentsMargins(8, 2, 8, 2)
        hud_layout.setSpacing(6)

        self.lbl_status = QLabel(t("map_status_computing", constellation="Starlink"))
        self.lbl_status.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.lbl_status.setStyleSheet("color: #38bdf8;")
        hud_layout.addWidget(self.lbl_status)

        hud_layout.addStretch()

        btn_style = """
            QPushButton {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #475569;
                border-radius: 4px;
                padding: 3px 8px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38bdf8;
            }
        """

        self.btn_tare = QPushButton("🎯 Tare 0°")
        self.btn_tare.setStyleSheet(
            "background-color: #0284c7; color: white; border: 1px solid #38bdf8; "
            "border-radius: 4px; padding: 3px 8px; font-weight: bold; font-size: 11px;"
        )
        self.btn_tare.clicked.connect(self.tare_requested.emit)
        hud_layout.addWidget(self.btn_tare)

        self.btn_toggle_sky = QPushButton("🧭 Skyview: ON")
        self.btn_toggle_sky.setStyleSheet(btn_style)
        self.btn_toggle_sky.clicked.connect(self._on_toggle_sky_clicked)
        hud_layout.addWidget(self.btn_toggle_sky)

        self.btn_center = QPushButton(t("map_btn_center"))
        self.btn_center.setStyleSheet(btn_style)
        self.btn_center.clicked.connect(self._on_center_clicked)
        hud_layout.addWidget(self.btn_center)

        self.btn_world = QPushButton(t("map_btn_world"))
        self.btn_world.setStyleSheet(btn_style)
        self.btn_world.clicked.connect(self._on_world_clicked)
        hud_layout.addWidget(self.btn_world)

        self.btn_toggle_fp = QPushButton(t("map_btn_footprints_on"))
        self.btn_toggle_fp.setStyleSheet(btn_style)
        self.btn_toggle_fp.clicked.connect(self._on_toggle_fp_clicked)
        hud_layout.addWidget(self.btn_toggle_fp)

        self.btn_night = QPushButton(t("map_btn_night_off"))
        self.btn_night.setStyleSheet(btn_style)
        self.btn_night.clicked.connect(self._on_night_clicked)
        hud_layout.addWidget(self.btn_night)

        self.lbl_zoom = QLabel(t("map_zoom_label", z=10))
        self.lbl_zoom.setStyleSheet("color: #94a3b8; font-weight: bold; padding: 0 4px;")
        hud_layout.addWidget(self.lbl_zoom)

        self.btn_zoom_in = QPushButton("➕")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.setStyleSheet(btn_style)
        self.btn_zoom_in.clicked.connect(self._on_zoom_in_clicked)
        hud_layout.addWidget(self.btn_zoom_in)

        self.btn_zoom_out = QPushButton("➖")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.setStyleSheet(btn_style)
        self.btn_zoom_out.clicked.connect(self._on_zoom_out_clicked)
        hud_layout.addWidget(self.btn_zoom_out)

        layout.addWidget(self.hud_bar)

        self.canvas = FootprintMapCanvas(self.tile_manager, self)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        layout.addWidget(self.canvas, stretch=1)

        register_language_listener(lambda _: self.retranslate_ui())

    def retranslate_ui(self):
        self.btn_center.setText(t("map_btn_center"))
        self.btn_world.setText(t("map_btn_world"))
        self.btn_toggle_fp.setText(
            t("map_btn_footprints_on") if self.canvas.show_footprints else t("map_btn_footprints_off")
        )
        self.btn_toggle_sky.setText("🧭 Skyview: ON" if self.canvas.show_sky_dome else "🧭 Skyview: OFF")
        self.btn_night.setText(t("map_btn_night_on") if self.canvas.night_filter else t("map_btn_night_off"))
        self.lbl_zoom.setText(t("map_zoom_label", z=self.canvas.zoom))
        self.canvas.update()

    def set_perf_test_checker(self, checker):
        self.tile_manager.set_perf_test_checker(checker)

    def set_theme(self, is_dark: bool):
        self.canvas.set_theme(is_dark)
        if is_dark:
            self.hud_bar.setStyleSheet("background: #0f172a; border-bottom: 1px solid #334155; padding: 4px;")
            self.lbl_status.setStyleSheet("color: #38bdf8;")
        else:
            self.hud_bar.setStyleSheet("background: #f1f5f9; border-bottom: 1px solid #cbd5e1; padding: 4px;")
            self.lbl_status.setStyleSheet("color: #0284c7;")

    def update_data(self,
                    footprints: list[dict],
                    obs_lat: float,
                    obs_lon: float,
                    obs_alt_m: float,
                    heading_deg: float,
                    constellation_name: str = "",
                    visible_satellites: list[dict] = None,
                    pitch_deg: float = 0.0,
                    roll_deg: float = 0.0,
                    ground_speed_kmh: float = 0.0,
                    gps_track_deg: float = 0.0,
                    crab_angle_deg: float = 0.0):
        self.canvas.update_data(
            footprints, obs_lat, obs_lon, obs_alt_m, heading_deg, constellation_name,
            visible_satellites=visible_satellites,
            pitch_deg=pitch_deg,
            roll_deg=roll_deg,
            ground_speed_kmh=ground_speed_kmh,
            gps_track_deg=gps_track_deg,
            crab_angle_deg=crab_angle_deg
        )

        c_name = constellation_name or self.canvas.constellation_name
        self._cached_footprints = footprints
        self._cached_c_name = c_name

        covering_count = sum(1 for f in footprints if f.get("covers_observer"))
        status_tag = t("map_status_covered", count=covering_count) if covering_count > 0 else t("map_status_no_coverage")
        self._cached_status_tag = status_tag

        if footprints:
            radius = int(footprints[0]["footprint_radius_km"])
            self.lbl_status.setText(
                t("map_status_title",
                  constellation=c_name,
                  count=len(footprints),
                  radius=radius,
                  status=status_tag)
            )
        else:
            self.lbl_status.setText(t("map_status_computing", constellation=c_name))

    def _on_zoom_changed(self, z: int):
        self.lbl_zoom.setText(t("map_zoom_label", z=z))

    def _on_toggle_sky_clicked(self):
        state = self.canvas.toggle_sky_dome()
        self.btn_toggle_sky.setText("🧭 Skyview: ON" if state else "🧭 Skyview: OFF")

    def _on_night_clicked(self):
        state = self.canvas.toggle_night_filter()
        self.btn_night.setText(t("map_btn_night_on") if state else t("map_btn_night_off"))

    def _on_center_clicked(self):
        self.canvas.center_on_aircraft()

    def _on_world_clicked(self):
        self.canvas.reset_world_view()

    def _on_toggle_fp_clicked(self):
        state = self.canvas.toggle_footprints()
        self.btn_toggle_fp.setText(t("map_btn_footprints_on") if state else t("map_btn_footprints_off"))

    def _on_zoom_in_clicked(self):
        self.canvas.zoom_in()

    def _on_zoom_out_clicked(self):
        self.canvas.zoom_out()
