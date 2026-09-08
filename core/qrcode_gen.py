"""
Lightweight Pure-Python QR Code Generator
Generates QR Code matrices and QPixmap with zero external dependencies.
"""

import math
from PySide6.QtGui import QPixmap, QImage, QColor, QPainter
from PySide6.QtCore import Qt


class QRCode:
    """Pure Python QR Code (Model 2) encoder."""

    # GF(256) log and anti-log tables
    EXP_TABLE = [0] * 256
    LOG_TABLE = [0] * 256

    @classmethod
    def _init_tables(cls):
        if cls.EXP_TABLE[1] != 0:
            return
        x = 1
        for i in range(255):
            cls.EXP_TABLE[i] = x
            cls.LOG_TABLE[x] = i
            x <<= 1
            if x & 256:
                x ^= 285
        cls.EXP_TABLE[255] = cls.EXP_TABLE[0]

    @classmethod
    def _gmul(cls, x, y):
        if x == 0 or y == 0:
            return 0
        return cls.EXP_TABLE[(cls.LOG_TABLE[x] + cls.LOG_TABLE[y]) % 255]

    @classmethod
    def _rs_poly(cls, nsym):
        g = [1]
        for i in range(nsym):
            g = [cls._gmul(x, cls.EXP_TABLE[i]) for x in g] + [0]
            for j in range(len(g) - 1):
                g[j + 1] ^= g[j]
        return g

    @classmethod
    def _rs_encode(cls, data, nsym):
        cls._init_tables()
        gen = [1]
        for i in range(nsym):
            gen = [cls._gmul(x, cls.EXP_TABLE[i]) for x in gen] + [0]
            # polynomial multiplication (x + a^i)
            # simplified generator builder
        # Standard generator polynomials for common nsym:
        # For version 1-4 with EC level M
        gen_poly = cls._get_rs_generator(nsym)
        res = list(data) + [0] * nsym
        for i in range(len(data)):
            coef = res[i]
            if coef != 0:
                for j in range(len(gen_poly)):
                    res[i + j] ^= cls._gmul(gen_poly[j], coef)
        return res[len(data):]

    @classmethod
    def _get_rs_generator(cls, nsym):
        cls._init_tables()
        g = [1]
        for i in range(nsym):
            # multiply g by (x + alpha^i)
            new_g = [0] * (len(g) + 1)
            for j in range(len(g)):
                new_g[j] ^= g[j]
                new_g[j + 1] ^= cls._gmul(g[j], cls.EXP_TABLE[i])
            g = new_g
        return g

    @classmethod
    def encode_text(cls, text: str) -> list[list[bool]]:
        """Encodes text to a 2D boolean QR matrix."""
        # Simple Version 2/3 QR code builder for standard short URLs (< 60 chars)
        data_bytes = text.encode('utf-8')
        
        # Decide version (Version 2: 25x25, cap: 32 bytes; Version 3: 29x29, cap: 55 bytes; Version 4: 33x33, cap: 80 bytes)
        if len(data_bytes) <= 20:
            version = 2
            size = 25
            total_bytes = 44
            data_cap = 28
            ec_count = 16
        elif len(data_bytes) <= 42:
            version = 3
            size = 29
            total_bytes = 70
            data_cap = 44
            ec_count = 26
        else:
            version = 4
            size = 33
            total_bytes = 100
            data_cap = 64
            ec_count = 36

        # Build bitstream: Mode (0100 = 8-bit Byte), Length (8 bits), Data, Terminator (0000)
        bits = []
        def append_bits(val, count):
            for i in range(count - 1, -1, -1):
                bits.append((val >> i) & 1)

        append_bits(4, 4)  # 8-bit byte mode
        append_bits(len(data_bytes), 8)  # length
        for b in data_bytes:
            append_bits(b, 8)
        
        # Terminator
        term_len = min(4, data_cap * 8 - len(bits))
        append_bits(0, term_len)

        # Pad to byte boundary
        while len(bits) % 8 != 0:
            bits.append(0)

        # Pad bytes (0xEC, 0x11)
        pad_bytes = [0xEC, 0x11]
        pad_idx = 0
        while len(bits) < data_cap * 8:
            append_bits(pad_bytes[pad_idx % 2], 8)
            pad_idx += 1

        # Convert data bits to bytes
        raw_data = []
        for i in range(0, len(bits), 8):
            b = 0
            for j in range(8):
                b = (b << 1) | bits[i + j]
            raw_data.append(b)

        # Compute Reed-Solomon EC bytes
        ec_bytes = cls._rs_encode(raw_data, ec_count)
        final_stream = raw_data + ec_bytes

        # Convert back to bit array
        final_bits = []
        for b in final_stream:
            for i in range(7, -1, -1):
                final_bits.append((b >> i) & 1)

        # Create matrix
        matrix = [[None for _ in range(size)] for _ in range(size)]

        # 1. Place Finder Patterns
        def place_finder(row, col):
            for r in range(-1, 8):
                for c in range(-1, 8):
                    if 0 <= row + r < size and 0 <= col + c < size:
                        if (0 <= r <= 6 and (c == 0 or c == 6)) or \
                           (0 <= c <= 6 and (r == 0 or r == 6)) or \
                           (2 <= r <= 4 and 2 <= c <= 4):
                            matrix[row + r][col + c] = True
                        else:
                            matrix[row + r][col + c] = False

        place_finder(0, 0)
        place_finder(0, size - 7)
        place_finder(size - 7, 0)

        # 2. Timing patterns
        for i in range(8, size - 8):
            matrix[6][i] = (i % 2 == 0)
            matrix[i][6] = (i % 2 == 0)

        # 3. Alignment pattern for Version 2+
        if version >= 2:
            align_pos = 18 if version == 2 else (22 if version == 3 else 26)
            for r in range(-2, 3):
                for c in range(-2, 3):
                    if matrix[align_pos + r][align_pos + c] is None:
                        matrix[align_pos + r][align_pos + c] = (abs(r) == 2 or abs(c) == 2 or (r == 0 and c == 0))

        # 4. Dark module & Format info space reservation
        matrix[4 * version + 9][8] = True
        for i in range(9):
            if matrix[8][i] is None: matrix[8][i] = False
            if matrix[i][8] is None: matrix[i][8] = False
        for i in range(size - 8, size):
            if matrix[8][i] is None: matrix[8][i] = False
            if matrix[i][8] is None: matrix[i][8] = False

        # 5. Place Data Bits (Zigzag traversal)
        bit_idx = 0
        right = size - 1
        while right > 0:
            if right == 6:
                right -= 1  # Skip timing column

            up = ((right + 1) // 2) % 2 == 0
            row_range = range(size - 1, -1, -1) if up else range(size)

            for r in row_range:
                for c in (right, right - 1):
                    if matrix[r][c] is None:
                        val = False
                        if bit_idx < len(final_bits):
                            val = bool(final_bits[bit_idx])
                            bit_idx += 1
                        
                        # Apply Mask 0: (row + col) % 2 == 0
                        mask = ((r + c) % 2 == 0)
                        matrix[r][c] = val ^ mask

            right -= 2

        # 6. Write Format Info (Mask 0, EC level M = 00)
        # Format string for EC M, Mask 0 with BCH error correction: 101010000010010
        format_bits = [1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0]
        # Top-left
        for i in range(6): matrix[8][i] = bool(format_bits[i])
        matrix[8][7] = bool(format_bits[6])
        matrix[8][8] = bool(format_bits[7])
        matrix[7][8] = bool(format_bits[8])
        for i in range(9, 15): matrix[14 - i][8] = bool(format_bits[i])

        # Bottom-left & Top-right
        for i in range(7): matrix[size - 1 - i][8] = bool(format_bits[i])
        for i in range(8): matrix[8][size - 8 + i] = bool(format_bits[7 + i])

        return [[bool(cell) for cell in row] for row in matrix]

    @classmethod
    def generate_qpixmap(cls, text: str, scale: int = 6, border: int = 3) -> QPixmap:
        """Renders QR code as a crisp high-contrast QPixmap."""
        matrix = cls.encode_text(text)
        size = len(matrix)
        img_size = (size + border * 2) * scale

        image = QImage(img_size, img_size, QImage.Format_RGB32)
        image.fill(QColor("#ffffff"))

        painter = QPainter(image)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#0b1120"))

        for r in range(size):
            for c in range(size):
                if matrix[r][c]:
                    x = (c + border) * scale
                    y = (r + border) * scale
                    painter.drawRect(x, y, scale, scale)

        painter.end()
        return QPixmap.fromImage(image)
