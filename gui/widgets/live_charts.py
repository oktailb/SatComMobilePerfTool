"""
High-Performance Real-Time Charts using PyQtGraph
Plots Live Throughput (Mbps), RTT Latency (ms), and TCP Retransmissions / Packet Loss.
Displays live instantaneous numerical gauges next to each graph (on the right).
Supports Day/Night mode themes and dynamic internationalization.
"""

import collections
import pyqtgraph as pg
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from core.i18n import t, register_language_listener


class RealtimeChartsWidget(QWidget):
    def __init__(self, history_len: int = 120, parent=None):
        super().__init__(parent)
        self.history_len = history_len
        self.is_dark_theme = True
        self._peak_bw = 0.0

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(6)

        tick_font = QFont("Segoe UI", 8)

        # -------------------------------------------------------------
        # Row 1: Throughput (Plot + Right Value Gauge Card)
        # -------------------------------------------------------------
        row1 = QHBoxLayout()
        row1.setSpacing(6)

        self.plot_bw = pg.PlotWidget()
        self.plot_bw.showGrid(x=True, y=True, alpha=0.2)
        self.plot_bw.setLabel('left', 'Kbps', size='9pt')
        self.plot_bw.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_bw.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_bw.getAxis('bottom').setStyle(tickFont=tick_font)
        self.plot_bw.getViewBox().setLimits(yMin=0.0)
        self.plot_bw.getViewBox().setMouseEnabled(x=True, y=False)
        self.plot_bw.enableAutoRange(axis=pg.ViewBox.YAxis, enable=False)
        self.plot_bw.setYRange(0.0, 10.0, padding=0.0)
        self.plot_bw.setXRange(0.0, float(self.history_len), padding=0.0)
        self.curve_bw = self.plot_bw.plot(
            pen=pg.mkPen(color='#38bdf8', width=2),
            name="Throughput"
        )
        row1.addWidget(self.plot_bw, stretch=5)

        self.card_bw = QFrame()
        self.card_bw.setMinimumWidth(130)
        self.card_bw.setMaximumWidth(170)
        card1_layout = QVBoxLayout(self.card_bw)
        card1_layout.setContentsMargins(8, 8, 8, 8)
        card1_layout.setSpacing(2)
        card1_layout.setAlignment(Qt.AlignCenter)

        self.lbl_card_bw_title = QLabel("THROUGHPUT")
        self.lbl_card_bw_title.setAlignment(Qt.AlignCenter)
        self.lbl_card_bw_title.setStyleSheet("font-size: 9px; font-weight: bold; color: #94a3b8; text-transform: uppercase;")
        card1_layout.addWidget(self.lbl_card_bw_title)

        self.lbl_val_bw = QLabel("0.0")
        self.lbl_val_bw.setAlignment(Qt.AlignCenter)
        self.lbl_val_bw.setStyleSheet("font-size: 24pt; font-weight: bold; color: #38bdf8;")
        card1_layout.addWidget(self.lbl_val_bw)

        self.lbl_unit_bw = QLabel("Kbps")
        self.lbl_unit_bw.setAlignment(Qt.AlignCenter)
        self.lbl_unit_bw.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
        card1_layout.addWidget(self.lbl_unit_bw)

        self.lbl_peak_bw = QLabel("Moy 15s: 0.0 | Tot: 0.0")
        self.lbl_peak_bw.setAlignment(Qt.AlignCenter)
        self.lbl_peak_bw.setStyleSheet("font-size: 9px; font-weight: bold; color: #7dd3fc; margin-top: 2px;")
        card1_layout.addWidget(self.lbl_peak_bw)

        row1.addWidget(self.card_bw, stretch=1)
        main_layout.addLayout(row1, stretch=1)

        # -------------------------------------------------------------
        # Row 2: Latency RTT & Jitter (Plot + Right Value Gauge Card)
        # -------------------------------------------------------------
        row2 = QHBoxLayout()
        row2.setSpacing(6)

        self.plot_rtt = pg.PlotWidget()
        self.plot_rtt.showGrid(x=True, y=True, alpha=0.2)
        self.plot_rtt.setLabel('left', 'ms', size='9pt')
        self.plot_rtt.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_rtt.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_rtt.getAxis('bottom').setStyle(tickFont=tick_font)
        self.plot_rtt.getViewBox().setLimits(yMin=0.0)
        self.plot_rtt.getViewBox().setMouseEnabled(x=True, y=False)
        self.plot_rtt.enableAutoRange(axis=pg.ViewBox.YAxis, enable=False)
        self.plot_rtt.setYRange(0.0, 100.0, padding=0.0)
        self.plot_rtt.setXLink(self.plot_bw)
        self.curve_rtt = self.plot_rtt.plot(
            pen=pg.mkPen(color='#f59e0b', width=2),
            name="RTT"
        )
        self.curve_jitter = self.plot_rtt.plot(
            pen=pg.mkPen(color='#a855f7', width=1.5, style=Qt.DashLine),
            name="Jitter"
        )
        row2.addWidget(self.plot_rtt, stretch=5)

        self.card_rtt = QFrame()
        self.card_rtt.setMinimumWidth(130)
        self.card_rtt.setMaximumWidth(170)
        card2_layout = QVBoxLayout(self.card_rtt)
        card2_layout.setContentsMargins(8, 8, 8, 8)
        card2_layout.setSpacing(2)
        card2_layout.setAlignment(Qt.AlignCenter)

        self.lbl_card_rtt_title = QLabel("LATENCY / RTT")
        self.lbl_card_rtt_title.setAlignment(Qt.AlignCenter)
        self.lbl_card_rtt_title.setStyleSheet("font-size: 9px; font-weight: bold; color: #94a3b8; text-transform: uppercase;")
        card2_layout.addWidget(self.lbl_card_rtt_title)

        self.lbl_val_rtt = QLabel("0.0")
        self.lbl_val_rtt.setAlignment(Qt.AlignCenter)
        self.lbl_val_rtt.setStyleSheet("font-size: 20pt; font-weight: bold; color: #f59e0b;")
        card2_layout.addWidget(self.lbl_val_rtt)

        self.lbl_unit_rtt = QLabel("ms RTT")
        self.lbl_unit_rtt.setAlignment(Qt.AlignCenter)
        self.lbl_unit_rtt.setStyleSheet("font-size: 10px; font-weight: bold; color: #94a3b8;")
        card2_layout.addWidget(self.lbl_unit_rtt)

        self.lbl_val_jitter = QLabel("Jitter: 0.0 ms")
        self.lbl_val_jitter.setAlignment(Qt.AlignCenter)
        self.lbl_val_jitter.setStyleSheet("font-size: 9px; font-weight: bold; color: #a855f7; margin-top: 2px;")
        card2_layout.addWidget(self.lbl_val_jitter)

        row2.addWidget(self.card_rtt, stretch=1)
        main_layout.addLayout(row2, stretch=1)

        # -------------------------------------------------------------
        # Row 3: Loss & Retransmissions (Plot + Right Value Gauge Card)
        # -------------------------------------------------------------
        row3 = QHBoxLayout()
        row3.setSpacing(6)

        self.plot_loss = pg.PlotWidget()
        self.plot_loss.showGrid(x=True, y=True, alpha=0.2)
        self.plot_loss.setLabel('left', 'Loss (%)', size='9pt')
        self.plot_loss.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_loss.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_loss.getAxis('bottom').setStyle(tickFont=tick_font)
        self.plot_loss.getViewBox().setLimits(yMin=0.0, yMax=100.0)
        self.plot_loss.getViewBox().setMouseEnabled(x=True, y=False)
        self.plot_loss.enableAutoRange(axis=pg.ViewBox.YAxis, enable=False)
        self.plot_loss.setYRange(0.0, 100.0, padding=0.0)
        self.plot_loss.setXLink(self.plot_bw)
        self.curve_loss = self.plot_loss.plot(
            pen=pg.mkPen(color='#ef4444', width=2),
            name="Loss %"
        )
        self.curve_retrans = None
        row3.addWidget(self.plot_loss, stretch=5)

        self.card_loss = QFrame()
        self.card_loss.setMinimumWidth(130)
        self.card_loss.setMaximumWidth(170)
        card3_layout = QVBoxLayout(self.card_loss)
        card3_layout.setContentsMargins(8, 8, 8, 8)
        card3_layout.setSpacing(2)
        card3_layout.setAlignment(Qt.AlignCenter)

        self.lbl_card_loss_title = QLabel("PACKET LOSS")
        self.lbl_card_loss_title.setAlignment(Qt.AlignCenter)
        self.lbl_card_loss_title.setStyleSheet("font-size: 9px; font-weight: bold; color: #94a3b8; text-transform: uppercase;")
        card3_layout.addWidget(self.lbl_card_loss_title)

        self.lbl_val_loss = QLabel("0.0 %")
        self.lbl_val_loss.setAlignment(Qt.AlignCenter)
        self.lbl_val_loss.setStyleSheet("font-size: 20pt; font-weight: bold; color: #10b981;")
        card3_layout.addWidget(self.lbl_val_loss)

        self.lbl_unit_loss = QLabel("Loss Rate")
        self.lbl_unit_loss.setAlignment(Qt.AlignCenter)
        self.lbl_unit_loss.setStyleSheet("font-size: 10px; font-weight: bold; color: #94a3b8;")
        card3_layout.addWidget(self.lbl_unit_loss)

        self.lbl_val_retrans = QLabel("Retrans: 0")
        self.lbl_val_retrans.setAlignment(Qt.AlignCenter)
        self.lbl_val_retrans.setStyleSheet("font-size: 9px; font-weight: bold; color: #ec4899; margin-top: 2px;")
        card3_layout.addWidget(self.lbl_val_retrans)

        row3.addWidget(self.card_loss, stretch=1)
        main_layout.addLayout(row3, stretch=1)

        # Data buffers
        self.x_data = collections.deque(maxlen=self.history_len)
        self.bw_data = collections.deque(maxlen=self.history_len)
        self.rtt_data = collections.deque(maxlen=self.history_len)
        self.jitter_data = collections.deque(maxlen=self.history_len)
        self.loss_data = collections.deque(maxlen=self.history_len)
        self.retrans_data = collections.deque(maxlen=self.history_len)

        self._t_counter = 0

        self.apply_theme(True)
        self.retranslate_ui()
        register_language_listener(lambda _: self.retranslate_ui())

    def apply_theme(self, is_dark: bool):
        self.is_dark_theme = is_dark
        bg_col = '#0f172a' if is_dark else '#ffffff'
        fg_col = '#94a3b8' if is_dark else '#475569'
        title_col = '#e2e8f0' if is_dark else '#0f172a'

        for p in [self.plot_bw, self.plot_rtt, self.plot_loss]:
            p.setBackground(bg_col)
            p.getAxis('left').setTextPen(fg_col)
            p.getAxis('bottom').setTextPen(fg_col)

        card_style = (
            "background-color: #0f172a; border: 1px solid #334155; border-radius: 6px;"
            if is_dark else
            "background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        self.card_bw.setStyleSheet(card_style)
        self.card_rtt.setStyleSheet(card_style)
        self.card_loss.setStyleSheet(card_style)

        title_style = f"font-size: 9px; font-weight: bold; color: {fg_col}; text-transform: uppercase;"
        self.lbl_card_bw_title.setStyleSheet(title_style)
        self.lbl_card_rtt_title.setStyleSheet(title_style)
        self.lbl_card_loss_title.setStyleSheet(title_style)
        self.lbl_unit_bw.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {fg_col};")
        self.lbl_unit_rtt.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {fg_col};")
        self.lbl_unit_loss.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {fg_col};")

        self.retranslate_ui()

    def retranslate_ui(self):
        title_col = '#e2e8f0' if self.is_dark_theme else '#0f172a'
        self.plot_bw.setTitle(t("chart_throughput"), size="10pt", color=title_col, bold=True)
        self.plot_rtt.setTitle(t("chart_latency_jitter"), size="10pt", color=title_col, bold=True)
        self.plot_loss.setTitle(t("chart_loss_retrans"), size="10pt", color=title_col, bold=True)

    def append_metrics(self, throughput_mbps: float, rtt_ms: float,
                       jitter_ms: float, loss_pct: float, retrans: int):
        self._t_counter += 1
        self.x_data.append(self._t_counter)

        safe_bw = max(0.0, float(throughput_mbps))
        safe_rtt = max(0.0, float(rtt_ms)) if rtt_ms >= 0 else 0.0
        safe_jitter = max(0.0, float(jitter_ms))
        safe_loss = max(0.0, min(100.0, float(loss_pct)))
        safe_retrans = max(0, int(retrans))

        self.bw_data.append(safe_bw)
        self.rtt_data.append(safe_rtt)
        self.jitter_data.append(safe_jitter)
        self.loss_data.append(safe_loss)
        self.retrans_data.append(safe_retrans)

        # Update curves
        x_arr = list(self.x_data)
        self.curve_bw.setData(x_arr, list(self.bw_data))
        self.curve_rtt.setData(x_arr, list(self.rtt_data))
        self.curve_jitter.setData(x_arr, list(self.jitter_data))
        self.curve_loss.setData(x_arr, list(self.loss_data))

        # Time window scrolling: start at [0, history_len], then smoothly follow latest time
        if self._t_counter <= self.history_len:
            self.plot_bw.setXRange(0.0, float(self.history_len), padding=0.0)
        else:
            self.plot_bw.setXRange(float(self._t_counter - self.history_len), float(self._t_counter), padding=0.0)

        # Dynamic scaling for Throughput: minimum top of 10.0 Mbps, strictly anchored at 0.0 Y-min (no negative values)
        max_bw = max(self.bw_data) if self.bw_data else 0.0
        top_bw = max(10.0, max_bw * 1.15)
        self.plot_bw.setYRange(0.0, top_bw, padding=0.0)

        # Dynamic scaling for Latency: minimum top of 100.0 ms, strictly anchored at 0.0 Y-min (no negative values)
        max_rtt = max(max(self.rtt_data, default=0.0), max(self.jitter_data, default=0.0))
        top_rtt = max(100.0, max_rtt * 1.15)
        self.plot_rtt.setYRange(0.0, top_rtt, padding=0.0)

        # Packet loss is strictly framed between 0% and 100%
        self.plot_loss.setYRange(0.0, 100.0, padding=0.0)

        # Update live numerical gauge cards on the right (including 15s sliding & total averages)
        self.lbl_val_bw.setText(f"{safe_bw:.1f}")
        bw_list = [v for v in self.bw_data if v > 0]
        bw_15s = list(self.bw_data)[-15:]
        bw_15s_pos = [v for v in bw_15s if v > 0]
        avg_15s_bw = (sum(bw_15s_pos) / len(bw_15s_pos)) if bw_15s_pos else 0.0
        avg_tot_bw = (sum(bw_list) / len(bw_list)) if bw_list else 0.0
        self.lbl_peak_bw.setText(f"Moy 15s: {avg_15s_bw:.0f}\nMoy Tot: {avg_tot_bw:.0f} Kbps")

        if rtt_ms >= 0:
            self.lbl_val_rtt.setText(f"{rtt_ms:.0f}")
            self.lbl_val_rtt.setStyleSheet("font-size: 20pt; font-weight: bold; color: #f59e0b;")
        else:
            self.lbl_val_rtt.setText("TIMEOUT")
            self.lbl_val_rtt.setStyleSheet("font-size: 13pt; font-weight: bold; color: #ef4444;")

        rtt_15s = list(self.rtt_data)[-15:]
        avg_15s_rtt = (sum(rtt_15s) / len(rtt_15s)) if rtt_15s else 0.0
        self.lbl_val_jitter.setText(f"Jit: {safe_jitter:.1f}ms | Moy 15s: {avg_15s_rtt:.0f}ms")

        self.lbl_val_loss.setText(f"{safe_loss:.1f} %")
        if safe_loss > 0.0:
            self.lbl_val_loss.setStyleSheet("font-size: 20pt; font-weight: bold; color: #ef4444;")
        else:
            self.lbl_val_loss.setStyleSheet("font-size: 20pt; font-weight: bold; color: #10b981;")

        loss_15s = list(self.loss_data)[-15:]
        avg_15s_loss = (sum(loss_15s) / len(loss_15s)) if loss_15s else 0.0
        self.lbl_val_retrans.setText(f"Retr: {safe_retrans} | Moy 15s: {avg_15s_loss:.1f}%")

    def reset(self):
        self.x_data.clear()
        self.bw_data.clear()
        self.rtt_data.clear()
        self.jitter_data.clear()
        self.loss_data.clear()
        self.retrans_data.clear()
        self._t_counter = 0
        self._peak_bw = 0.0
        self.curve_bw.clear()
        self.curve_rtt.clear()
        self.curve_jitter.clear()
        self.curve_loss.clear()
        if hasattr(self, 'curve_retrans') and self.curve_retrans:
            self.curve_retrans.clear()
        self.lbl_val_bw.setText("0.0")
        self.lbl_peak_bw.setText("Peak: 0.0 Kbps")
        self.lbl_val_rtt.setText("0.0")
        self.lbl_val_jitter.setText("Jitter: 0.0 ms")
        self.lbl_val_loss.setText("0.0 %")
        self.lbl_val_loss.setStyleSheet("font-size: 20pt; font-weight: bold; color: #10b981;")
        self.lbl_val_retrans.setText("Retrans: 0")
        self.plot_bw.setXRange(0.0, float(self.history_len), padding=0.0)
        self.plot_bw.setYRange(0.0, 10.0, padding=0.0)
        self.plot_rtt.setYRange(0.0, 100.0, padding=0.0)
        self.plot_loss.setYRange(0.0, 100.0, padding=0.0)
