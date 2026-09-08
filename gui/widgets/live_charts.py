"""
High-Performance Real-Time Charts using PyQtGraph
Plots Live Throughput (Mbps), RTT Latency (ms), and TCP Retransmissions / Packet Loss.
Supports Day/Night mode themes and dynamic internationalization.
"""

import collections
import pyqtgraph as pg
from PySide6.QtWidgets import QWidget, QVBoxLayout
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from core.i18n import t, register_language_listener


class RealtimeChartsWidget(QWidget):
    def __init__(self, history_len: int = 120, parent=None):
        super().__init__(parent)
        self.history_len = history_len
        self.is_dark_theme = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        tick_font = QFont("Segoe UI", 8)

        # Plot 1: Throughput (Mbps)
        self.plot_bw = pg.PlotWidget()
        self.plot_bw.showGrid(x=True, y=True, alpha=0.2)
        self.plot_bw.setLabel('left', 'Mbps', size='9pt')
        self.plot_bw.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_bw.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_bw.getAxis('bottom').setStyle(tickFont=tick_font)
        self.plot_bw.enableAutoRange(axis=pg.ViewBox.YAxis, enable=True)
        self.curve_bw = self.plot_bw.plot(
            pen=pg.mkPen(color='#38bdf8', width=2),
            name="Throughput"
        )
        layout.addWidget(self.plot_bw)

        # Plot 2: Latency RTT (ms) & Jitter
        self.plot_rtt = pg.PlotWidget()
        self.plot_rtt.showGrid(x=True, y=True, alpha=0.2)
        self.plot_rtt.setLabel('left', 'ms', size='9pt')
        self.plot_rtt.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_rtt.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_rtt.getAxis('bottom').setStyle(tickFont=tick_font)
        self.curve_rtt = self.plot_rtt.plot(
            pen=pg.mkPen(color='#f59e0b', width=2),
            name="RTT"
        )
        self.curve_jitter = self.plot_rtt.plot(
            pen=pg.mkPen(color='#a855f7', width=1.5, style=Qt.DashLine),
            name="Jitter"
        )
        layout.addWidget(self.plot_rtt)

        # Plot 3: TCP Retransmissions & Packet Loss (%)
        self.plot_loss = pg.PlotWidget()
        self.plot_loss.showGrid(x=True, y=True, alpha=0.2)
        self.plot_loss.setLabel('left', 'Retrans / Loss %', size='9pt')
        self.plot_loss.setLabel('bottom', 'Time (s)', size='9pt')
        self.plot_loss.getAxis('left').setStyle(tickFont=tick_font)
        self.plot_loss.getAxis('bottom').setStyle(tickFont=tick_font)
        self.curve_loss = self.plot_loss.plot(
            pen=pg.mkPen(color='#ef4444', width=2),
            name="Loss %"
        )
        self.curve_retrans = self.plot_loss.plot(
            pen=pg.mkPen(color='#ec4899', width=1.5),
            name="Retrans"
        )
        layout.addWidget(self.plot_loss)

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
        self.bw_data.append(max(0.0, throughput_mbps))
        self.rtt_data.append(max(0.0, rtt_ms))
        self.jitter_data.append(max(0.0, jitter_ms))
        self.loss_data.append(max(0.0, loss_pct))
        self.retrans_data.append(max(0, retrans))

        # Update curves
        x_arr = list(self.x_data)
        self.curve_bw.setData(x_arr, list(self.bw_data))
        self.curve_rtt.setData(x_arr, list(self.rtt_data))
        self.curve_jitter.setData(x_arr, list(self.jitter_data))
        self.curve_loss.setData(x_arr, list(self.loss_data))
        self.curve_retrans.setData(x_arr, list(self.retrans_data))

    def reset(self):
        self.x_data.clear()
        self.bw_data.clear()
        self.rtt_data.clear()
        self.jitter_data.clear()
        self.loss_data.clear()
        self.retrans_data.clear()
        self._t_counter = 0
        self.curve_bw.clear()
        self.curve_rtt.clear()
        self.curve_jitter.clear()
        self.curve_loss.clear()
        self.curve_retrans.clear()
