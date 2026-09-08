"""
Antenna Polar Radiation & Performance Pattern Widget
Visualizes throughput / attenuation as a function of relative incidence angle
to identify rotor masking, fuselage shadow, and antenna gain pattern.
Supports Day/Night mode themes and multilingual labels.
"""

import math
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont
from core.i18n import t


class AntennaHeatmapWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(250, 250)
        # 36 sectors of 10 degrees each with [sum_mbps, count]
        self.az_sectors = [[0.0, 0] for _ in range(36)]
        self.max_observed_mbps = 100.0
        self.is_dark_theme = True

    def set_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        self.update()

    def add_sample(self, rel_azimuth_deg: float, throughput_mbps: float):
        if throughput_mbps > 0:
            idx = int((rel_azimuth_deg % 360.0) // 10)
            self.az_sectors[idx][0] += throughput_mbps
            self.az_sectors[idx][1] += 1
            if throughput_mbps > self.max_observed_mbps:
                self.max_observed_mbps = throughput_mbps
            self.update()

    def reset(self):
        self.az_sectors = [[0.0, 0] for _ in range(36)]
        self.max_observed_mbps = 100.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        size = min(w, h) - 20
        cx, cy = w / 2.0, h / 2.0
        r_max = size / 2.0

        bg_color = QColor(15, 23, 42) if self.is_dark_theme else QColor(241, 245, 249)
        title_color = QColor(148, 163, 184) if self.is_dark_theme else QColor(30, 41, 59)
        grid_color = QColor(51, 65, 85) if self.is_dark_theme else QColor(148, 163, 184)
        empty_sector_bg = QColor(30, 41, 59, 120) if self.is_dark_theme else QColor(226, 232, 240, 180)

        # Background
        painter.fillRect(self.rect(), bg_color)

        # Title
        painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
        painter.setPen(title_color)
        painter.drawText(QRectF(0, 4, w, 16), Qt.AlignCenter, t("heatmap_title"))

        # Grid rings
        painter.setPen(QPen(grid_color, 1, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r_max * 0.33, r_max * 0.33)
        painter.drawEllipse(QPointF(cx, cy), r_max * 0.66, r_max * 0.66)
        painter.drawEllipse(QPointF(cx, cy), r_max, r_max)

        # Draw 36 sectors
        span = 10.0
        for i in range(36):
            sum_mbps, count = self.az_sectors[i]
            avg_mbps = (sum_mbps / count) if count > 0 else 0.0

            # Radius proportional to throughput
            if avg_mbps > 0:
                norm = min(1.0, avg_mbps / max(1.0, self.max_observed_mbps))
                r_sec = r_max * (0.15 + 0.85 * norm)
                
                # Color scale: Red (low) -> Yellow (mid) -> Green/Cyan (high)
                hue = int(180.0 * norm)
                brush_color = QColor.fromHsv(hue, 220, 230, 180)
                painter.setBrush(QBrush(brush_color))
                painter.setPen(QPen(brush_color.darker(120), 1))
            else:
                r_sec = r_max * 0.12
                painter.setBrush(QBrush(empty_sector_bg))
                painter.setPen(QPen(grid_color, 1))

            start_deg = (90.0 - (i * span + span)) * 16.0
            painter.drawPie(
                QRectF(cx - r_sec, cy - r_sec, r_sec * 2, r_sec * 2),
                int(start_deg),
                int(span * 16.0)
            )

        # Center indicator
        painter.setBrush(QBrush(QColor(14, 165, 233)))
        painter.setPen(QPen(Qt.white, 1.5))
        painter.drawEllipse(QPointF(cx, cy), 4, 4)
