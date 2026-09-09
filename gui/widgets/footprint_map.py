"""
2D Cartographic Satellite Footprint & Ground Coverage Map Widget
Displays real-time sub-satellite positions and theoretical ground coverage footprints
(circles/polygons dynamically sized by orbital altitude and elevation masks)
with OpenStreetMap (OSM) standard raster tiles up to zoom 19, offline fallback,
and automatic pause of tile downloads during active network performance tests.
"""

import math
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame
)
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, Slot, QTimer
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QPolygonF, QPixmap
)

from assets.world_map_data import CONTINENTS_POLYGONS
from core.tile_manager import TileManager
from core.i18n import t, register_language_listener


def get_geodesic_circle_points(lat0_deg: float, lon0_deg: float, psi_deg: float, num_points: int = 32) -> list[tuple[float, float]]:
    """
    Computes a geodesic circle of angular radius psi_deg around (lat0_deg, lon0_deg)
    on the Earth's sphere using spherical trigonometry. Returns list of (lon, lat) points.
    """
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

        # Telemetry & Footprints state
        self.obs_lat: float = 34.6328
        self.obs_lon: float = 135.2289
        self.obs_alt_m: float = 10.0
        self.heading_deg: float = 0.0
        self.footprints: list[dict] = []
        self.constellation_name: str = "Iridium NEXT"
        self.show_footprints: bool = True
        self.is_dark_theme: bool = True
        self.night_filter: bool = True

        # Web Mercator state (OSM standard tiles, up to zoom 19)
        self.center_lon: float = 135.2289
        self.center_lat: float = 34.6328
        self.zoom: int = 5

        # Pan interaction
        self._dragging: bool = False
        self._last_mouse_pos: QPointF = None

        # Prefetch lookahead timer (debounced 250ms)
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
        """Debounces prefetch requests by 250ms after viewport movement or zoom."""
        self._prefetch_timer.start(250)

    def _run_prefetch(self):
        """
        Calculates and enqueues lookahead tiles ahead of time:
        1. ~1 screen buffer around current viewport at the same zoom level.
        2. Same geographic coverage at zoom + 1.
        3. Same geographic coverage at zoom - 1.
        """
        w = self.width()
        h = self.height()
        if w <= 10 or h <= 10:
            return

        c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)

        # Visible bounds in world coordinates
        v_min_x = c_px - w / 2.0
        v_max_x = c_px + w / 2.0
        v_min_y = c_py - h / 2.0
        v_max_y = c_py + h / 2.0

        n_tiles = 2 ** self.zoom

        # 1. Visible tiles set (already requested by get_tile)
        vis_tiles = set()
        for tx in range(int(math.floor(v_min_x / 256.0)), int(math.floor(v_max_x / 256.0)) + 1):
            for ty in range(max(0, int(math.floor(v_min_y / 256.0))), min(n_tiles - 1, int(math.floor(v_max_y / 256.0))) + 1):
                vis_tiles.add((self.zoom, tx % n_tiles, ty))

        # 2. Buffer: ~1 screen around at same zoom level (3x3 screen area minus visible)
        ext_min_x = c_px - 1.5 * w
        ext_max_x = c_px + 1.5 * w
        ext_min_y = c_py - 1.5 * h
        ext_max_y = c_py + 1.5 * h

        same_z_list = []
        for tx in range(int(math.floor(ext_min_x / 256.0)), int(math.floor(ext_max_x / 256.0)) + 1):
            for ty in range(max(0, int(math.floor(ext_min_y / 256.0))), min(n_tiles - 1, int(math.floor(ext_max_y / 256.0))) + 1):
                t = (self.zoom, tx % n_tiles, ty)
                if t not in vis_tiles:
                    tile_cx = tx * 256.0 + 128.0
                    tile_cy = ty * 256.0 + 128.0
                    dist_sq = (tile_cx - c_px) ** 2 + (tile_cy - c_py) ** 2
                    same_z_list.append((dist_sq, t))

        # Sort buffer tiles nearest to screen center first
        same_z_list.sort(key=lambda item: item[0])
        same_z_tiles = [item[1] for item in same_z_list]

        # Geographic coordinates of visible screen
        top_lat, left_lon = self.world_px_to_latlon(v_min_x, v_min_y, self.zoom)
        bot_lat, right_lon = self.world_px_to_latlon(v_max_x, v_max_y, self.zoom)

        # 3. Same geographic area at zoom - 1
        z_minus_tiles = []
        if self.zoom > 1:
            zm = self.zoom - 1
            n_zm = 2 ** zm
            px1, py1 = self.latlon_to_world_px(top_lat, left_lon, zm)
            px2, py2 = self.latlon_to_world_px(bot_lat, right_lon, zm)
            c_px_m, c_py_m = self.latlon_to_world_px(self.center_lat, self.center_lon, zm)
            zm_list = []
            for tx in range(int(math.floor(min(px1, px2) / 256.0)), int(math.floor(max(px1, px2) / 256.0)) + 1):
                for ty in range(max(0, int(math.floor(min(py1, py2) / 256.0))), min(n_zm - 1, int(math.floor(max(py1, py2) / 256.0))) + 1):
                    tile_cx = tx * 256.0 + 128.0
                    tile_cy = ty * 256.0 + 128.0
                    dist_sq = (tile_cx - c_px_m) ** 2 + (tile_cy - c_py_m) ** 2
                    zm_list.append((dist_sq, (zm, tx % n_zm, ty)))
            zm_list.sort(key=lambda item: item[0])
            z_minus_tiles = [item[1] for item in zm_list]

        # 4. Same geographic area at zoom + 1
        z_plus_tiles = []
        if self.zoom < 19:
            zp = self.zoom + 1
            n_zp = 2 ** zp
            px1, py1 = self.latlon_to_world_px(top_lat, left_lon, zp)
            px2, py2 = self.latlon_to_world_px(bot_lat, right_lon, zp)
            c_px_p, c_py_p = self.latlon_to_world_px(self.center_lat, self.center_lon, zp)
            zp_list = []
            for tx in range(int(math.floor(min(px1, px2) / 256.0)), int(math.floor(max(px1, px2) / 256.0)) + 1):
                for ty in range(max(0, int(math.floor(min(py1, py2) / 256.0))), min(n_zp - 1, int(math.floor(max(py1, py2) / 256.0))) + 1):
                    tile_cx = tx * 256.0 + 128.0
                    tile_cy = ty * 256.0 + 128.0
                    dist_sq = (tile_cx - c_px_p) ** 2 + (tile_cy - c_py_p) ** 2
                    zp_list.append((dist_sq, (zp, tx % n_zp, ty)))
            zp_list.sort(key=lambda item: item[0])
            z_plus_tiles = [item[1] for item in zp_list]

        self.tile_manager.prefetch_tiles("osm", same_z_tiles, z_minus_tiles, z_plus_tiles)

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

    def update_data(self, footprints: list[dict], obs_lat: float, obs_lon: float, obs_alt_m: float,
                    heading_deg: float, constellation_name: str = ""):
        self.footprints = footprints
        self.obs_lat = obs_lat
        self.obs_lon = obs_lon
        self.obs_alt_m = obs_alt_m
        self.heading_deg = heading_deg
        if constellation_name:
            self.constellation_name = constellation_name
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
        self.center_lon = self.obs_lon
        self.center_lat = self.obs_lat
        self.zoom = 12  # street / base view around helicopter
        self.zoom_changed.emit(self.zoom)
        self.schedule_prefetch()
        self.update()

    def reset_world_view(self):
        self.center_lon = 0.0
        self.center_lat = 20.0
        self.zoom = 1
        self.zoom_changed.emit(self.zoom)
        self.schedule_prefetch()
        self.update()

    def toggle_footprints(self) -> bool:
        self.show_footprints = not self.show_footprints
        self.update()
        return self.show_footprints

    # Web Mercator projection helpers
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

    # Mouse Events for Panning & Zooming
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._last_mouse_pos = event.position()

    def mouseMoveEvent(self, event):
        if self._dragging and self._last_mouse_pos:
            delta = event.position() - self._last_mouse_pos
            self._last_mouse_pos = event.position()

            w = 256.0 * (2.0 ** self.zoom)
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

        pos = event.position()
        cx_screen = self.width() / 2.0
        cy_screen = self.height() / 2.0

        # Point under cursor in geographic coordinates
        c_px, c_py = self.latlon_to_world_px(self.center_lat, self.center_lon, self.zoom)
        cursor_world_x = c_px + (pos.x() - cx_screen)
        cursor_world_y = c_py + (pos.y() - cy_screen)
        cur_lat, cur_lon = self.world_px_to_latlon(cursor_world_x, cursor_world_y, self.zoom)

        old_zoom = self.zoom
        if delta > 0 and self.zoom < 19:
            self.zoom += 1
        elif delta < 0 and self.zoom > 1:
            self.zoom -= 1

        if self.zoom != old_zoom:
            # Re-center so cursor point stays at the same screen position
            n_cur_px, n_cur_py = self.latlon_to_world_px(cur_lat, cur_lon, self.zoom)
            n_c_px = n_cur_px - (pos.x() - cx_screen)
            n_c_py = n_cur_py - (pos.y() - cy_screen)
            new_c_lat, new_c_lon = self.world_px_to_latlon(n_c_px, n_c_py, self.zoom)

            self.center_lat = max(-82.0, min(82.0, new_c_lat))
            self.center_lon = (new_c_lon + 180.0) % 360.0 - 180.0
            self.zoom_changed.emit(self.zoom)
            self.schedule_prefetch()
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Theme Colors for base canvas & fallback
        if self.is_dark_theme:
            ocean_color = QColor(10, 15, 29)
            land_color = QColor(30, 41, 59)
            coast_color = QColor(71, 85, 105)
            grid_color = QColor(51, 65, 85, 50)
            text_color = QColor(148, 163, 184)
            equator_color = QColor(56, 189, 248, 60)
        else:
            ocean_color = QColor(224, 242, 254)
            land_color = QColor(241, 245, 249)
            coast_color = QColor(148, 163, 184)
            grid_color = QColor(203, 213, 225, 90)
            text_color = QColor(71, 85, 105)
            equator_color = QColor(2, 132, 199, 70)

        # 1. Fill Base Ocean
        painter.fillRect(self.rect(), ocean_color)

        # 2. Draw Offline Vector Continents (Always acts as seamless base layer)
        painter.setBrush(QBrush(land_color))
        painter.setPen(QPen(coast_color, 1))
        for cont_name, poly_pts in CONTINENTS_POLYGONS.items():
            screen_poly = QPolygonF()
            for lon, lat in poly_pts:
                sx, sy = self.geo_to_screen(lon, lat)
                screen_poly.append(QPointF(sx, sy))
            painter.drawPolygon(screen_poly)

        # 3. Draw OpenStreetMap Standard Tiles (Pure OSM, No API Key, Free)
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
                    if self.is_dark_theme and self.night_filter:
                        # Subtle night mode dimming overlay to keep OSM streets gentle on eyes in dark theme
                        painter.fillRect(int(screen_tx), int(screen_ty), 256, 256, QColor(15, 23, 42, 90))

        # 4. Lat/Lon Graticule (Lines of Latitude / Longitude)
        painter.setPen(QPen(grid_color, 1, Qt.DashLine))
        for lat in range(-60, 90, 30):
            _, y = self.geo_to_screen(0, lat)
            if 0 <= y <= h:
                if lat == 0:
                    painter.setPen(QPen(equator_color, 1.2, Qt.SolidLine))
                else:
                    painter.setPen(QPen(grid_color, 1, Qt.DashLine))
                painter.drawLine(0, int(y), w, int(y))

        for lon in range(-180, 180, 30):
            x, _ = self.geo_to_screen(lon, 0)
            if 0 <= x <= w:
                painter.setPen(QPen(grid_color, 1, Qt.DashLine))
                painter.drawLine(int(x), 0, int(x), h)

        # 5. Draw Satellite Footprints (Coverage Disks)
        covering_sats = []
        if self.show_footprints:
            for sat in self.footprints:
                lat = sat["lat"]
                lon = sat["lon"]
                psi_deg = sat["psi_deg"]
                covers = sat.get("covers_observer", False)
                if covers:
                    covering_sats.append(sat)

                # Generate circle polygon points on sphere
                circle_pts = get_geodesic_circle_points(lat, lon, psi_deg, num_points=32)

                segments = [[]]
                prev_lon = None
                for c_lon, c_lat in circle_pts:
                    if prev_lon is not None and abs(c_lon - prev_lon) > 180.0:
                        segments.append([])
                    sx, sy = self.geo_to_screen(c_lon, c_lat)
                    segments[-1].append(QPointF(sx, sy))
                    prev_lon = c_lon

                if covers:
                    brush_c = QColor(16, 185, 129, 50)  # Emerald green translucent
                    pen_c = QColor(16, 185, 129, 190)
                    pen_w = 2.0
                else:
                    brush_c = QColor(56, 189, 248, 25)  # Sky blue translucent
                    pen_c = QColor(56, 189, 248, 80)
                    pen_w = 1.0

                painter.setBrush(QBrush(brush_c))
                painter.setPen(QPen(pen_c, pen_w))

                for seg in segments:
                    if len(seg) >= 3:
                        poly = QPolygonF(seg)
                        painter.drawPolygon(poly)

        # 6. Draw Satellite Subpoints (Icons & Labels)
        font_sat = QFont("Segoe UI", 7, QFont.Bold)
        painter.setFont(font_sat)

        for sat in self.footprints:
            lat = sat["lat"]
            lon = sat["lon"]
            sx, sy = self.geo_to_screen(lon, lat)

            if sx < -50 or sx > w + 50 or sy < -50 or sy > h + 50:
                continue

            covers = sat.get("covers_observer", False)

            if covers:
                sat_dot_col = QColor(16, 185, 129)
                border_col = Qt.white
                radius = 6.0
            else:
                sat_dot_col = QColor(56, 189, 248) if self.is_dark_theme else QColor(2, 132, 199)
                border_col = QColor(15, 23, 42) if not self.is_dark_theme else QColor(255, 255, 255)
                radius = 4.0

            painter.setBrush(QBrush(sat_dot_col))
            painter.setPen(QPen(border_col, 1.2))
            painter.drawEllipse(QPointF(sx, sy), radius, radius)

            # Label (always for covering sats or if zoomed in)
            if covers or self.zoom <= 8:
                painter.setPen(QColor(241, 245, 249) if self.is_dark_theme else QColor(15, 23, 42))
                clean_name = sat["name"].replace("STARLINK-", "SL-")
                painter.drawText(QPointF(sx + 7, sy + 3), clean_name)

        # 7. Line of Sight between Helicopter and Covering Satellites
        ac_x, ac_y = self.geo_to_screen(self.obs_lon, self.obs_lat)
        for sat in covering_sats:
            sx, sy = self.geo_to_screen(sat["lon"], sat["lat"])
            link_pen = QPen(QColor(16, 185, 129, 200), 1.5, Qt.DashLine)
            painter.setPen(link_pen)
            painter.drawLine(QPointF(ac_x, ac_y), QPointF(sx, sy))

        # 8. Draw Helicopter / Observer Location
        painter.save()
        painter.translate(ac_x, ac_y)

        # Outer range pulse
        pulse_brush = QBrush(QColor(245, 158, 11, 40))
        painter.setBrush(pulse_brush)
        painter.setPen(QPen(QColor(245, 158, 11, 150), 1.5))
        painter.drawEllipse(QPointF(0, 0), 14, 14)

        # Rotate heading
        painter.rotate(self.heading_deg)

        # Aircraft symbol
        helo_path = QPainterPath()
        helo_path.moveTo(0, -9)
        helo_path.lineTo(6, 6)
        helo_path.lineTo(0, 3)
        helo_path.lineTo(-6, 6)
        helo_path.closeSubpath()

        painter.setBrush(QBrush(QColor(245, 158, 11)))
        painter.setPen(QPen(Qt.white, 1.2))
        painter.drawPath(helo_path)

        # Rotor blade line
        painter.setPen(QPen(QColor(245, 158, 11), 2))
        painter.drawLine(-11, -3, 11, -3)

        painter.restore()

        # Coordinates label
        painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
        painter.setPen(QColor(245, 158, 11))
        lat_str = f"{abs(self.obs_lat):.4f}°{'N' if self.obs_lat >= 0 else 'S'}"
        lon_str = f"{abs(self.obs_lon):.4f}°{'E' if self.obs_lon >= 0 else 'W'}"
        ac_label = t("map_aircraft_label", lat=lat_str, lon=lon_str)
        painter.drawText(QPointF(ac_x + 16, ac_y + 4), ac_label)

        # 9. Legend / Status Overlay (Bottom Left)
        leg_rect = QRectF(10, h - 34, 430, 24)
        leg_bg = QColor(15, 23, 42, 220) if self.is_dark_theme else QColor(255, 255, 255, 230)
        leg_border = QColor(51, 65, 85) if self.is_dark_theme else QColor(203, 213, 225)
        painter.setBrush(QBrush(leg_bg))
        painter.setPen(QPen(leg_border, 1))
        painter.drawRoundedRect(leg_rect, 4, 4)

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(text_color)
        radius_sample = f"{int(self.footprints[0]['footprint_radius_km'])} km" if self.footprints else "N/A"
        leg_txt = t("map_legend_bar", radius=radius_sample, sats=len(covering_sats), zoom=self.zoom)
        q_stats = self.tile_manager.get_queue_stats()
        if q_stats["prefetch"] > 0 and not self.tile_manager.is_perf_test_active():
            leg_txt += t("map_legend_prefetch", count=q_stats["prefetch"])
        painter.drawText(leg_rect, Qt.AlignCenter, leg_txt)


class FootprintMapWidget(QWidget):
    """
    Complete 2D Footprint Map Widget container with OpenStreetMap standard tiles (zoom 1-19),
    on-screen Glass Cockpit controls, and automatic suspension during network benchmark tests.
    """
    def __init__(self, tile_manager: TileManager = None, parent=None):
        super().__init__(parent)
        if tile_manager is None:
            self.tile_manager = TileManager()
        else:
            self.tile_manager = tile_manager

        self._cached_footprints: list[dict] = []
        self._cached_c_name: str = "Iridium NEXT"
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

        self.lbl_status = QLabel(t("map_status_computing", constellation="Iridium NEXT"))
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

        self.btn_night = QPushButton(t("map_btn_night_on"))
        self.btn_night.setStyleSheet(btn_style)
        self.btn_night.clicked.connect(self._on_night_clicked)
        hud_layout.addWidget(self.btn_night)

        # Zoom Readout & Buttons
        self.lbl_zoom = QLabel(t("map_zoom_label", z=5))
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

        # Main Map Canvas
        self.canvas = FootprintMapCanvas(self.tile_manager, self)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        layout.addWidget(self.canvas, stretch=1)

        register_language_listener(lambda _: self.retranslate_ui())

    def retranslate_ui(self):
        """Retranslates all UI strings dynamically when language changes."""
        self.btn_center.setText(t("map_btn_center"))
        self.btn_world.setText(t("map_btn_world"))
        self.btn_toggle_fp.setText(
            t("map_btn_footprints_on") if self.canvas.show_footprints else t("map_btn_footprints_off")
        )
        if self.canvas.is_dark_theme:
            self.btn_night.setText(
                t("map_btn_night_on") if self.canvas.night_filter else t("map_btn_night_off")
            )
        else:
            self.btn_night.setText(t("map_btn_day"))

        self.lbl_zoom.setText(t("map_zoom_label", z=self.canvas.zoom))

        if self._cached_footprints:
            radius = int(self._cached_footprints[0]["footprint_radius_km"])
            self.lbl_status.setText(
                t("map_status_title",
                  constellation=self._cached_c_name,
                  count=len(self._cached_footprints),
                  radius=radius,
                  status=self._cached_status_tag)
            )
        else:
            self.lbl_status.setText(
                t("map_status_computing", constellation=self._cached_c_name or self.canvas.constellation_name)
            )

        self.canvas.update()

    def set_perf_test_checker(self, checker):
        """Connects the benchmark active check function to automatically pause downloads."""
        self.tile_manager.set_perf_test_checker(checker)

    def set_theme(self, is_dark: bool):
        self.canvas.set_theme(is_dark)
        if is_dark:
            self.hud_bar.setStyleSheet("background: #0f172a; border-bottom: 1px solid #334155; padding: 4px;")
            self.lbl_status.setStyleSheet("color: #38bdf8;")
            self.btn_night.setText(t("map_btn_night_on") if self.canvas.night_filter else t("map_btn_night_off"))
        else:
            self.hud_bar.setStyleSheet("background: #f1f5f9; border-bottom: 1px solid #cbd5e1; padding: 4px;")
            self.lbl_status.setStyleSheet("color: #0284c7;")
            self.btn_night.setText(t("map_btn_day"))

    def update_data(self, footprints: list[dict], obs_lat: float, obs_lon: float, obs_alt_m: float,
                    heading_deg: float, constellation_name: str = ""):
        self.canvas.update_data(footprints, obs_lat, obs_lon, obs_alt_m, heading_deg, constellation_name)

        # Update HUD label
        c_name = constellation_name or self.canvas.constellation_name
        self._cached_footprints = footprints
        self._cached_c_name = c_name

        covering_count = sum(1 for f in footprints if f.get("covers_observer"))
        perf_pause = self.tile_manager.is_perf_test_active()
        q_stats = self.tile_manager.get_queue_stats()
        prefetch_tag = t("map_tag_prefetch", count=q_stats["prefetch"]) if q_stats["prefetch"] > 0 and not perf_pause else ""

        if perf_pause:
            status_tag = t("map_status_perf_paused")
        else:
            status_tag = (
                t("map_status_covered", count=covering_count) + prefetch_tag
                if covering_count > 0 else
                t("map_status_no_coverage") + prefetch_tag
            )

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
