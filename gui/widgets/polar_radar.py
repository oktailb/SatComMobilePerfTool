"""
Polar Radar / Skyview Widget
Renders sky dome, satellites, helicopter orientation (Heading), antenna beam,
and rotor/fuselage obstruction zones.
Integrates vertical Pitch slider, horizontal Roll slider, and direct Heading display/control on Radar.
Supports Day/Night mode themes and multilingual labels.
"""

import math
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QPushButton
)
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QRadialGradient
)
from core.i18n import t, register_language_listener


class RadarCanvas(QWidget):
    """Inner canvas rendering the 360-degree celestial dome, satellites, and helicopter orientation."""
    heading_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self.satellites: list[dict] = []
        self.heading_deg: float = 0.0
        self.pitch_deg: float = 0.0
        self.roll_deg: float = 0.0
        self.lat: float = 43.4367
        self.lon: float = 5.2150
        self.alt_m: float = 30.0
        self.primary_sat_name: str = ""
        self.is_dark_theme = True

    def set_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        self.update()

    def update_data(self, satellites: list[dict], heading_deg: float, pitch_deg: float, roll_deg: float,
                    lat: float = None, lon: float = None, alt_m: float = None):
        self.satellites = satellites
        self.heading_deg = heading_deg
        self.pitch_deg = pitch_deg
        self.roll_deg = roll_deg
        if lat is not None: self.lat = lat
        if lon is not None: self.lon = lon
        if alt_m is not None: self.alt_m = alt_m
        if satellites:
            self.primary_sat_name = satellites[0]["name"]
        else:
            self.primary_sat_name = ""
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        step = 5.0 if (event.modifiers() & Qt.ShiftModifier) else 1.0
        if delta > 0:
            new_hdg = (self.heading_deg + step) % 360.0
        else:
            new_hdg = (self.heading_deg - step + 360.0) % 360.0
        self.heading_deg = round(new_hdg, 1)
        self.heading_changed.emit(self.heading_deg)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._handle_mouse_angle(event.position())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._handle_mouse_angle(event.position())

    def _handle_mouse_angle(self, pos):
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        size = min(self.width(), self.height()) - 20
        r_max = size / 2.0
        # Allow dragging if within reasonable vicinity of the radar
        if dist <= r_max * 1.25:
            deg = (math.degrees(math.atan2(dy, dx)) + 90.0 + 360.0) % 360.0
            self.heading_deg = round(deg, 1)
            self.heading_changed.emit(self.heading_deg)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        width = self.width()
        height = self.height()
        size = min(width, height) - 20
        cx = width / 2.0
        cy = height / 2.0
        r_max = size / 2.0  # Horizon (0 deg elevation)

        # Colors based on Theme
        if self.is_dark_theme:
            bg_color = QColor(15, 23, 42)
            grad_c0 = QColor(30, 41, 59, 230)
            grad_c1 = QColor(15, 23, 42, 240)
            grad_c2 = QColor(10, 15, 30, 255)
            rim_color = QColor(51, 65, 85)
            grid_color = QColor(71, 85, 105, 120)
            spoke_color = QColor(71, 85, 105, 100)
            text_cardinal = QColor(148, 163, 184)
            text_sub = QColor(100, 116, 139)
        else:
            bg_color = QColor(241, 245, 249)
            grad_c0 = QColor(255, 255, 255, 255)
            grad_c1 = QColor(241, 245, 249, 255)
            grad_c2 = QColor(226, 232, 240, 255)
            rim_color = QColor(148, 163, 184)
            grid_color = QColor(148, 163, 184, 140)
            spoke_color = QColor(148, 163, 184, 120)
            text_cardinal = QColor(30, 41, 59)
            text_sub = QColor(71, 85, 105)

        # Background
        painter.fillRect(self.rect(), bg_color)

        # Radial Sky gradient
        grad = QRadialGradient(cx, cy, r_max)
        grad.setColorAt(0.0, grad_c0)
        grad.setColorAt(0.7, grad_c1)
        grad.setColorAt(1.0, grad_c2)
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(rim_color, 2))
        painter.drawEllipse(QPointF(cx, cy), r_max, r_max)

        # Draw Elevation Rings (0°, 30°, 60°)
        grid_pen = QPen(grid_color, 1, Qt.DashLine)
        painter.setPen(grid_pen)
        painter.setBrush(Qt.NoBrush)

        r_30 = r_max * (1.0 - 30.0 / 90.0)  # 30 deg elevation
        r_60 = r_max * (1.0 - 60.0 / 90.0)  # 60 deg elevation (Rotor boundary)
        painter.drawEllipse(QPointF(cx, cy), r_30, r_30)
        painter.drawEllipse(QPointF(cx, cy), r_60, r_60)

        # Draw Main Rotor Blade Sweep Zone (El >= 60 deg)
        rotor_zone_brush = QBrush(QColor(245, 158, 11, 35))
        painter.setBrush(rotor_zone_brush)
        painter.setPen(QPen(QColor(245, 158, 11, 90), 1, Qt.DotLine))
        painter.drawEllipse(QPointF(cx, cy), r_60, r_60)

        # Draw Azimuth Spokes every 30 deg
        spoke_pen = QPen(spoke_color, 1)
        painter.setPen(spoke_pen)
        for deg in range(0, 360, 30):
            rad = math.radians(deg - 90)  # 0 deg = North (Top)
            x2 = cx + r_max * math.cos(rad)
            y2 = cy + r_max * math.sin(rad)
            painter.drawLine(QPointF(cx, cy), QPointF(x2, y2))

        # Labels (N, E, S, W, and elevation degrees)
        font = QFont("Segoe UI", 9, QFont.Bold)
        painter.setFont(font)
        painter.setPen(text_cardinal)

        painter.drawText(QRectF(cx - 15, cy - r_max - 16, 30, 16), Qt.AlignCenter, "N")
        painter.drawText(QRectF(cx + r_max + 4, cy - 8, 20, 16), Qt.AlignCenter, "E")
        painter.drawText(QRectF(cx - 15, cy + r_max + 2, 30, 16), Qt.AlignCenter, "S")
        painter.drawText(QRectF(cx - r_max - 24, cy - 8, 20, 16), Qt.AlignCenter, "W")

        sub_font = QFont("Segoe UI", 7)
        painter.setFont(sub_font)
        painter.setPen(text_sub)
        painter.drawText(QPointF(cx + 4, cy - r_30 - 2), "30°")
        painter.drawText(QPointF(cx + 4, cy - r_60 - 2), "60° (Rotor)")

        # Draw Tail Boom Mask relative to helicopter heading
        tail_center_az = (self.heading_deg + 180.0) % 360.0
        span_deg = 40.0
        start_angle = (90.0 - (tail_center_az + span_deg / 2.0)) * 16.0
        painter.setBrush(QBrush(QColor(239, 68, 68, 40)))
        painter.setPen(QPen(QColor(239, 68, 68, 100), 1, Qt.DashLine))
        painter.drawPie(QRectF(cx - r_max, cy - r_max, r_max * 2, r_max * 2), int(start_angle), int(span_deg * 16))

        # Draw Satellites
        for sat in self.satellites:
            el = sat["elevation_deg"]
            az = sat["azimuth_deg"]
            r_sat = r_max * (1.0 - el / 90.0)
            rad_sat = math.radians(az - 90)
            sx = cx + r_sat * math.cos(rad_sat)
            sy = cy + r_sat * math.sin(rad_sat)

            is_primary = (sat["name"] == self.primary_sat_name)
            is_masked = sat.get("is_masked", False)
            in_rotor_risk = (el >= 60.0)

            if is_masked:
                sat_color = QColor(239, 68, 68)   # Red
            elif in_rotor_risk:
                sat_color = QColor(245, 158, 11)  # Amber
            else:
                sat_color = QColor(16, 185, 129)  # Green

            # Beam to primary satellite
            if is_primary:
                beam_pen = QPen(QColor(2, 132, 199) if not self.is_dark_theme else QColor(56, 189, 248), 2, Qt.SolidLine)
                painter.setPen(beam_pen)
                painter.drawLine(QPointF(cx, cy), QPointF(sx, sy))

            # Draw Sat Symbol
            dot_r = 7 if is_primary else 5
            painter.setBrush(QBrush(sat_color))
            painter.setPen(QPen(Qt.white if is_primary else (QColor(30, 41, 59) if self.is_dark_theme else QColor(255, 255, 255)), 1.5))
            painter.drawEllipse(QPointF(sx, sy), dot_r, dot_r)

            # Draw Label
            painter.setFont(QFont("Segoe UI", 7, QFont.Bold if is_primary else QFont.Normal))
            sat_label_color = (QColor(15, 23, 42) if not self.is_dark_theme else QColor(241, 245, 249)) if is_primary else (QColor(71, 85, 105) if not self.is_dark_theme else QColor(203, 213, 225))
            painter.setPen(sat_label_color)
            dist_km = sat.get("distance_km")
            dist_txt = f" • {int(round(dist_km))}km" if dist_km is not None else ""
            lbl = f"{sat['name'].replace('STARLINK-', 'SL-')}\n{el:.0f}°{dist_txt}"

            # Smart positioning: flip label to the left side if near right radar boundary to avoid clipping
            if sx > cx + r_max * 0.65:
                rect = QRectF(sx - 110, sy - 12, 102, 26)
                align = Qt.AlignRight | Qt.AlignVCenter
            else:
                rect = QRectF(sx + 8, sy - 12, 102, 26)
                align = Qt.AlignLeft | Qt.AlignVCenter
            painter.drawText(rect, align, lbl)

        # Heading Cursor Bug on Radar Outer Rim
        bug_rad = math.radians(self.heading_deg - 90)
        bx = cx + r_max * math.cos(bug_rad)
        by = cy + r_max * math.sin(bug_rad)
        painter.save()
        painter.translate(bx, by)
        painter.rotate(self.heading_deg)
        bug_path = QPainterPath()
        bug_path.moveTo(0, 2)
        bug_path.lineTo(-6, 10)
        bug_path.lineTo(6, 10)
        bug_path.closeSubpath()
        painter.setBrush(QBrush(QColor(56, 189, 248) if self.is_dark_theme else QColor(2, 132, 199)))
        painter.setPen(QPen(Qt.white, 1))
        painter.drawPath(bug_path)
        painter.restore()

        # Draw Helicopter Icon in Center
        self._draw_helicopter_icon(painter, cx, cy, self.heading_deg)

        # -------------------------------------------------------------
        # Direct Heading Readout Badge on Radar (Glass Cockpit Style)
        # -------------------------------------------------------------
        badge_w, badge_h = 104, 26
        badge_rect = QRectF(cx - badge_w / 2.0, cy - r_max + 14, badge_w, badge_h)
        badge_bg = QColor(15, 23, 42, 230) if self.is_dark_theme else QColor(255, 255, 255, 235)
        badge_border = QColor(56, 189, 248) if self.is_dark_theme else QColor(2, 132, 199)

        painter.setBrush(QBrush(badge_bg))
        painter.setPen(QPen(badge_border, 1.5))
        painter.drawRoundedRect(badge_rect, 6, 6)

        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        text_hdg_col = QColor(56, 189, 248) if self.is_dark_theme else QColor(2, 132, 199)
        painter.setPen(text_hdg_col)
        hdg_val_str = f"{t('hdg_label')} {int(round(self.heading_deg)) % 360:03d}°"
        painter.drawText(badge_rect, Qt.AlignCenter, hdg_val_str)

        # -------------------------------------------------------------
        # Live GPS Coordinates Readout on Radar (Glass Cockpit Style)
        # -------------------------------------------------------------
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor(148, 163, 184) if self.is_dark_theme else QColor(71, 85, 105))
        lat_dir = "N" if self.lat >= 0 else "S"
        lon_dir = "E" if self.lon >= 0 else "W"
        pos_str = f"📍 {abs(self.lat):.4f}°{lat_dir}  {abs(self.lon):.4f}°{lon_dir}  |  {t('radar_alt', alt=int(self.alt_m))}"
        painter.drawText(QRectF(6, height - 20, width - 12, 16), Qt.AlignLeft | Qt.AlignVCenter, pos_str)

    def _draw_helicopter_icon(self, painter: QPainter, cx: float, cy: float, heading_deg: float):
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(heading_deg)

        # Draw main rotor circle (dashed)
        painter.setPen(QPen(QColor(2, 132, 199) if not self.is_dark_theme else QColor(56, 189, 248), 1.5, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(0, 0), 24, 24)

        # Helicopter Fuselage Path
        path = QPainterPath()
        path.moveTo(0, -18)    # Nose
        path.lineTo(5, -8)     # Cockpit right
        path.lineTo(4, 8)      # Cabin right
        path.lineTo(1.5, 22)   # Tail boom
        path.lineTo(5, 24)     # Fenestron / Fin
        path.lineTo(0, 26)     # Tail end
        path.lineTo(-5, 24)    # Fenestron left
        path.lineTo(-1.5, 22)
        path.lineTo(-4, 8)     # Cabin left
        path.lineTo(-5, -8)    # Cockpit left
        path.closeSubpath()

        painter.setBrush(QBrush(QColor(2, 132, 199) if not self.is_dark_theme else QColor(14, 165, 233)))
        painter.setPen(QPen(QColor(255, 255, 255), 1.5))
        painter.drawPath(path)

        # Nose heading arrow
        painter.setBrush(QBrush(QColor(239, 68, 68)))
        painter.setPen(Qt.NoPen)
        arrow = QPainterPath()
        arrow.moveTo(0, -22)
        arrow.lineTo(3, -17)
        arrow.lineTo(-3, -17)
        arrow.closeSubpath()
        painter.drawPath(arrow)

        # Antenna mount position (on cabin roof)
        painter.setBrush(QBrush(QColor(250, 204, 21)))
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        painter.drawEllipse(QPointF(0, -2), 3, 3)

        painter.restore()


class PolarRadarWidget(QWidget):
    """
    Composite Radar View Widget:
    - Center: 360° Polar Radar Canvas with direct Heading badge & interactive mouse wheel/drag
    - Right: Vertical Pitch Slider (Nose Up/Down: +45° to -45°)
    - Bottom: Horizontal Roll Slider (Bank Angle: -60° to +60°) & Quick Level Button
    """
    pitch_changed = Signal(float)
    roll_changed = Signal(float)
    heading_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self.is_dark_theme = True

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(4)

        # Top row: Radar Canvas + Vertical Pitch Slider
        row_top = QHBoxLayout()
        row_top.setSpacing(6)

        self.canvas = RadarCanvas(self)
        self.canvas.heading_changed.connect(self.heading_changed.emit)
        row_top.addWidget(self.canvas, stretch=1)

        # Pitch control column (Vertical Slider)
        col_pitch = QVBoxLayout()
        col_pitch.setAlignment(Qt.AlignCenter)
        col_pitch.setSpacing(3)

        self.lbl_pitch_title = QLabel("PITCH")
        self.lbl_pitch_title.setAlignment(Qt.AlignCenter)
        self.lbl_pitch_title.setStyleSheet("font-size: 10px; font-weight: bold; color: #38bdf8;")
        col_pitch.addWidget(self.lbl_pitch_title)

        lbl_pitch_top = QLabel("+45°")
        lbl_pitch_top.setAlignment(Qt.AlignCenter)
        lbl_pitch_top.setStyleSheet("font-size: 8px; color: #94a3b8;")
        col_pitch.addWidget(lbl_pitch_top)

        # Vertical pitch slider: max 45 (top), min -45 (bottom)
        self.slider_pitch = QSlider(Qt.Vertical)
        self.slider_pitch.setRange(-45, 45)
        self.slider_pitch.setValue(0)
        self.slider_pitch.setTickPosition(QSlider.TicksRight)
        self.slider_pitch.setTickInterval(15)
        self.slider_pitch.valueChanged.connect(self._on_pitch_slider_changed)
        col_pitch.addWidget(self.slider_pitch, alignment=Qt.AlignCenter, stretch=1)

        lbl_pitch_bot = QLabel("-45°")
        lbl_pitch_bot.setAlignment(Qt.AlignCenter)
        lbl_pitch_bot.setStyleSheet("font-size: 8px; color: #94a3b8;")
        col_pitch.addWidget(lbl_pitch_bot)

        self.lbl_pitch_val = QLabel("+0.0°")
        self.lbl_pitch_val.setAlignment(Qt.AlignCenter)
        self.lbl_pitch_val.setStyleSheet("font-size: 10px; font-weight: bold; color: #f8fafc; background: #1e293b; padding: 2px 4px; border-radius: 4px; min-width: 42px;")
        col_pitch.addWidget(self.lbl_pitch_val)

        row_top.addLayout(col_pitch)
        main_layout.addLayout(row_top, stretch=1)

        # Bottom row: Horizontal Roll Slider
        row_roll = QHBoxLayout()
        row_roll.setSpacing(6)

        self.lbl_roll_title = QLabel("ROLL")
        self.lbl_roll_title.setStyleSheet("font-size: 10px; font-weight: bold; color: #38bdf8;")
        row_roll.addWidget(self.lbl_roll_title)

        lbl_roll_left = QLabel("-60°")
        lbl_roll_left.setStyleSheet("font-size: 8px; color: #94a3b8;")
        row_roll.addWidget(lbl_roll_left)

        self.slider_roll = QSlider(Qt.Horizontal)
        self.slider_roll.setRange(-60, 60)
        self.slider_roll.setValue(0)
        self.slider_roll.setTickPosition(QSlider.TicksBelow)
        self.slider_roll.setTickInterval(15)
        self.slider_roll.valueChanged.connect(self._on_roll_slider_changed)
        row_roll.addWidget(self.slider_roll, stretch=1)

        lbl_roll_right = QLabel("+60°")
        lbl_roll_right.setStyleSheet("font-size: 8px; color: #94a3b8;")
        row_roll.addWidget(lbl_roll_right)

        self.lbl_roll_val = QLabel("+0.0°")
        self.lbl_roll_val.setStyleSheet("font-size: 10px; font-weight: bold; color: #f8fafc; background: #1e293b; padding: 2px 4px; border-radius: 4px; min-width: 42px; text-align: center;")
        self.lbl_roll_val.setAlignment(Qt.AlignCenter)
        row_roll.addWidget(self.lbl_roll_val)

        self.btn_level = QPushButton("⟲ Level")
        self.btn_level.setToolTip("Reset Pitch & Roll to level flight (0°)")
        self.btn_level.setStyleSheet("font-size: 10px; padding: 2px 8px; background-color: #334155; color: #f8fafc; border-radius: 4px;")
        self.btn_level.clicked.connect(self._on_level_clicked)
        row_roll.addWidget(self.btn_level)

        main_layout.addLayout(row_roll)

        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

    def set_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        self.canvas.set_theme(is_dark)

        accent = "#38bdf8" if is_dark else "#0284c7"
        val_bg = "#1e293b" if is_dark else "#e2e8f0"
        val_fg = "#f8fafc" if is_dark else "#0f172a"
        btn_bg = "#334155" if is_dark else "#cbd5e1"
        btn_fg = "#f8fafc" if is_dark else "#0f172a"

        self.lbl_pitch_title.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {accent};")
        self.lbl_roll_title.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {accent};")
        self.lbl_pitch_val.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {val_fg}; background: {val_bg}; padding: 2px 4px; border-radius: 4px; min-width: 42px;")
        self.lbl_roll_val.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {val_fg}; background: {val_bg}; padding: 2px 4px; border-radius: 4px; min-width: 42px; text-align: center;")
        self.btn_level.setStyleSheet(f"font-size: 10px; padding: 2px 8px; background-color: {btn_bg}; color: {btn_fg}; border-radius: 4px;")

    def retranslate_ui(self):
        self.lbl_pitch_title.setText(t("pitch_slider").split("(")[0].strip() if "(" in t("pitch_slider") else "PITCH")
        self.lbl_roll_title.setText(t("roll_slider").split("(")[0].strip() if "(" in t("roll_slider") else "ROLL")
        self.btn_level.setText("⟲ " + t("btn_reset_attitude").replace("Reset ", "").replace("Remettre à ", ""))

    def update_data(self, satellites: list[dict], heading_deg: float, pitch_deg: float, roll_deg: float,
                    lat: float = None, lon: float = None, alt_m: float = None):
        self.canvas.update_data(satellites, heading_deg, pitch_deg, roll_deg, lat, lon, alt_m)

        if not self.slider_pitch.isSliderDown():
            self.slider_pitch.blockSignals(True)
            self.slider_pitch.setValue(int(round(pitch_deg)))
            self.slider_pitch.blockSignals(False)
            self.lbl_pitch_val.setText(f"{pitch_deg:+.1f}°")

        if not self.slider_roll.isSliderDown():
            self.slider_roll.blockSignals(True)
            self.slider_roll.setValue(int(round(roll_deg)))
            self.slider_roll.blockSignals(False)
            self.lbl_roll_val.setText(f"{roll_deg:+.1f}°")

    def _on_pitch_slider_changed(self, val: int):
        fval = float(val)
        self.lbl_pitch_val.setText(f"{fval:+.1f}°")
        self.pitch_changed.emit(fval)

    def _on_roll_slider_changed(self, val: int):
        fval = float(val)
        self.lbl_roll_val.setText(f"{fval:+.1f}°")
        self.roll_changed.emit(fval)

    def _on_level_clicked(self):
        self.slider_pitch.blockSignals(True)
        self.slider_roll.blockSignals(True)
        self.slider_pitch.setValue(0)
        self.slider_roll.setValue(0)
        self.lbl_pitch_val.setText("+0.0°")
        self.lbl_roll_val.setText("+0.0°")
        self.slider_pitch.blockSignals(False)
        self.slider_roll.blockSignals(False)
        self.pitch_changed.emit(0.0)
        self.roll_changed.emit(0.0)
