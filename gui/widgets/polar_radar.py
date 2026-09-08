"""
Polar Radar / Skyview Widget
Renders sky dome, satellites, helicopter orientation (Heading), antenna beam,
and rotor/fuselage obstruction zones.
Supports Day/Night mode themes and multilingual labels.
"""

import math
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QRadialGradient
)
from core.i18n import t


class PolarRadarWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self.satellites: list[dict] = []
        self.heading_deg: float = 0.0
        self.pitch_deg: float = 0.0
        self.roll_deg: float = 0.0
        self.primary_sat_name: str = ""
        self.is_dark_theme = True

    def set_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        self.update()

    def update_data(self, satellites: list[dict], heading_deg: float, pitch_deg: float, roll_deg: float):
        self.satellites = satellites
        self.heading_deg = heading_deg
        self.pitch_deg = pitch_deg
        self.roll_deg = roll_deg
        if satellites:
            self.primary_sat_name = satellites[0]["name"]
        else:
            self.primary_sat_name = ""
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
            lbl = f"{sat['name'].replace('STARLINK-', 'SL-')}\n{el:.0f}°"
            painter.drawText(QRectF(sx + 8, sy - 10, 80, 24), Qt.AlignLeft | Qt.AlignVCenter, lbl)

        # Draw Helicopter Icon in Center
        self._draw_helicopter_icon(painter, cx, cy, self.heading_deg)

    def _draw_helicopter_icon(self, painter: QPainter, cx: float, cy: float, heading_deg: float):
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(heading_deg)

        # Draw main rotor circle (dashed)
        painter.setPen(QPen(QColor(2, 132, 199) if not self.is_dark_theme else QColor(56, 189, 248), 1.5, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(0, 0), 24, 24)

        # Helicopter Fuselage Path (EC135 stylized)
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
