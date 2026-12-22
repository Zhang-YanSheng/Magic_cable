"""The splash screen shown while Magic Cable starts (the same style as the RF sequence builder)."""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QApplication, QSplashScreen

WIDTH = 460
HEIGHT = 200
BACKGROUND_COLOR = "#262b33"
TILE_COLOR = "#363d48"  # behind the icon
TEXT_COLOR = "#ffffff"
SUBTLE_TEXT_COLOR = "#a9b2bf"
BORDER_COLOR = "#4a5260"
TEXT_LEFT = 180  # left edge of the text, right of the icon


class StartupSplash(QSplashScreen):
    """Shows the icon and the name, and what is being done, until the main window opens."""

    def __init__(self, icon_path):
        super().__init__(draw_splash(icon_path))
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

    def show_status(self, text):
        """Show a progress line at the bottom. It is painted at once, because the caller is about to block."""
        self.showMessage(text)
        QApplication.processEvents()

    def drawContents(self, painter):
        # Like the default, but in line with the text above it.
        painter.setPen(QColor(SUBTLE_TEXT_COLOR))
        painter.setFont(make_font(9, False))
        area = self.rect().adjusted(TEXT_LEFT, 0, -16, -20)
        painter.drawText(area, Qt.AlignBottom | Qt.AlignLeft, self.message())


def make_font(point_size, bold):
    font = QFont()
    font.setPointSize(point_size)
    font.setBold(bold)
    return font


def draw_splash(icon_path):
    """Draw the picture of the splash screen: the icon on a tile, the name and what it does."""
    pixmap = QPixmap(WIDTH, HEIGHT)
    pixmap.fill(QColor(BACKGROUND_COLOR))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    # The icon on a rounded tile
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(TILE_COLOR))
    painter.drawRoundedRect(QRectF(24, 30, 140, 140), 14, 14)
    icon = QIcon(str(icon_path)).pixmap(120, 120)
    painter.drawPixmap(34, 40, icon)

    painter.setPen(QColor(TEXT_COLOR))
    painter.setFont(make_font(20, True))
    painter.drawText(TEXT_LEFT, 78, "Magic Cable")
    painter.setPen(QColor(SUBTLE_TEXT_COLOR))
    painter.setFont(make_font(9, False))
    painter.drawText(TEXT_LEFT, 102, "Relays COM-port messages")
    painter.drawText(TEXT_LEFT, 120, "to the lab instruments")

    # A thin border, so the splash stands out on any desktop
    painter.setPen(QColor(BORDER_COLOR))
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(0, 0, WIDTH - 1, HEIGHT - 1)
    painter.end()
    return pixmap
