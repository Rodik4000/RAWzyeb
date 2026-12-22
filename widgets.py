from pathlib import Path
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer
STYLE = """
QWidget {color:#ebebef; font-size:14px;}
QMainWindow, #bar {background:#28282b;}
#side, #inspector {background:#232326;}
#page, QListWidget, QGraphicsView {background:#18181a; border:0;}
QLabel#title {font-size:28px; font-weight:700;}
QLabel#sub {color:#a7a7ae; font-size:13px;}
QLabel#section {color:#aaaab1; font-weight:600; font-size:12px; margin-top:10px;}
QPushButton, QComboBox, QLineEdit {background:#38383d; border:0; border-radius:8px; padding:7px 11px;}
QPushButton:hover, QComboBox:hover {background:#49494f;}
QPushButton#nav {text-align:left; background:transparent; padding:9px;}
QPushButton#nav:hover {background:#333337;}
QPushButton#nav:checked {background:#414147;}
QPushButton:checked, QPushButton#primary {background:#087bf5; color:white;}
QPushButton#primary:hover {background:#3095ff;}
QPushButton:disabled {color:#888;}
QSlider::groove:horizontal {height:4px; background:#535359; border-radius:2px;}
QSlider::sub-page:horizontal {background:#1688ff; border-radius:2px;}
QSlider::handle:horizontal {background:#fafafa; width:14px; margin:-5px 0; border-radius:7px;}
QListWidget::item {border-radius:9px; padding:5px; border:2px solid transparent;}
QListWidget::item:selected {border-color:#1688ff; background:#203654;}
QScrollArea {border:0; background:transparent;}
QScrollBar:vertical {background:transparent; width:9px;}
QScrollBar::handle:vertical {background:#545459; border-radius:4px; min-height:24px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
#film, #strip {background:#202023; border:0;}
#stage, QGraphicsView {background:#101012; border:0;}
#tabs {background:#303033; border-radius:9px;}
QPushButton#flat, QPushButton#tab, QPushButton#fold {background:transparent; padding:7px;}
QPushButton#flat:hover, QPushButton#tab:hover, QPushButton#fold:hover {background:#37373a;}
QPushButton#flat:checked {color:#58acff; background:#243950;}
QPushButton#tab:checked {background:#535358;}
QPushButton#fold {text-align:left; font-size:17px; font-weight:600; padding-left:1px;}
QPushButton#nav {font-size:15px; padding:10px;}
QLineEdit {background:#303033;}
QLabel#file {font-weight:600; font-size:16px;}
QToolTip {color:white; background:#36363b; padding:4px;}
"""
ICONS = {
 "folder":"M2 7V5Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18ZM2 10H22",
 "all":"M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z",
 "fav":"M12 21L3 12C-2 5 7 0 12 7C17 0 26 5 21 12Z",
 "edit":"M2 6H7M11 6H22M2 18H14M18 18H22M7 3V9H11V3ZM14 15V21H18V15Z",
 "raw":"M3 16L12 21L21 16M3 12L12 17L21 12M3 8L12 3L21 8L12 13Z",
 "left":"M15 5L8 12L15 19", "right":"M9 5L16 12L9 19",
 "out":"M12 15V2M7 7L12 2L17 7M4 12V21H20V12",
 "undo":"M8 5L2 11L8 17M3 11H15Q22 11 21 19",
 "redo":"M16 5L22 11L16 17M21 11H9Q2 11 3 19",
 "turn":"M19 3V9H13M19 9A9 9 0 1 0 20 16",
 "crop":"M6 2V18H22M2 6H18V22",
 "eye":"M1 12Q12 -4 23 12Q12 28 1 12ZM9 12A3 3 0 1 0 15 12A3 3 0 1 0 9 12",
}


ICONS.update({
'fit':'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M7 9h10v6H7z',
'actual':'M17 10a7 7 0 1 0-14 0 7 7 0 1 0 14 0M15 15l6 6M8 9l2-2v6',
'copy':'M9 9h12v12H9zM5 15H3V3h12v2',
'paste':'M8 5H4v16h16V5h-4M8 3h8v4H8zM8 14l3 3 5-6',
'reset':'M3 4v6h6M3 10a9 9 0 1 1 2 8',
'grid':'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
'heart':'M12 21C9 18 2 14 2 8.5A5.4 5.4 0 0 1 12 5.7A5.4 5.4 0 0 1 22 8.5C22 14 15 18 12 21Z',
'raw':'M2 8l10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5',
'slide':'M3 7h5m4 0h9M3 17h10m4 0h4 M8 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
'folder':'M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM2 10h20',
'search':'M17 10a7 7 0 1 0-14 0 7 7 0 1 0 14 0M15 15l6 6',
'side':'M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3M9 4v16',
'left':'M15 5l-7 7 7 7','right':'M9 5l7 7-7 7','down':'M5 9l7 7 7-7',
'plus':'M5 12h14M12 5v14','minus':'M5 12h14',
'out':'M12 15V2m-5 5 5-5 5 5M5 10H3v11h18V10h-2',
'crop':'M6 2v16h16M2 6h16v16','turn':'M5 3v6h6M5 9a8 8 0 1 1 0 7',
'undo':'M9 5l-6 6 6 6M3 11h11q7 0 7 8','redo':'M15 5l6 6-6 6m6-6H10q-7 0-7 8',
'compare':'M12 2v20M9 5H3v14h6m6-14h6v14h-6','expand':'M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6',
'info':'M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0M12 11v5m0-9v.5',
'sun':'M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
'color':'M17 9a5 5 0 1 0-10 0 5 5 0 1 0 10 0M13 15a5 5 0 1 0-10 0 5 5 0 1 0 10 0M21 15a5 5 0 1 0-10 0 5 5 0 1 0 10 0',
'detail':'M2 20 12 3l10 17zM12 4v16',
'cam':'M3 7h5l2-3h4l2 3h5v13H3zM16 13a4 4 0 1 0-8 0 4 4 0 1 0 8 0',
'sort':'M4 6h15M4 12h11M4 18h6'})


def icon(key, color="#eaeaf0", filled=False):
    fill = color if filled else "none"
    svg = f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{ICONS[key]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="{fill}"/></svg>'
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pix)


def box(parent=None, horizontal=False, margin=0, spacing=8, name=""):
    widget = QWidget()
    widget.setObjectName(name)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(widget)
    layout.setContentsMargins(*([margin]*4))
    layout.setSpacing(spacing)
    if parent is not None:
        parent.addWidget(widget)
    layout.owner = widget
    return layout


def label(layout, text, name=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    layout.addWidget(w)
    return w


def button(layout, text, action, key="", tip="", name="", check=False):
    w = QPushButton(text)
    w.setObjectName(name)
    w.setCheckable(check)
    if key:
        w.setIcon(icon(key, "#53a7ff" if name == "nav" else "#ffffff"))
        w.setIconSize(QSize(18, 18))
    w.setToolTip(tip or text)
    w.setAccessibleName(text.strip() or tip)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda: action())
    layout.addWidget(w)
    return w



from functools import lru_cache


@lru_cache(maxsize=1)
def heart_pix():
    return icon("heart", "#ffffff").pixmap(21,21)


def logo():
    return QIcon(str(Path(__file__).with_name("rawzyeb.svg")))


class Tone(QSlider):
    def __init__(self, key):
        super().__init__(Qt.Horizontal)
        self.colors = {"temp": ["#3991fc","#888991","#ffbf53"],
                       "tint": ["#5fc985","#82848a","#e073d8"],
                       "sat": ["#83838b","#e89d55","#78c48c","#5589ff","#ba76ef"]}.get(key)
        self.setToolTip("Двойной щелчок сбрасывает значение")
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, e):
        e.ignore()

    def mouseDoubleClickEvent(self, e):
        self.setValue(0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self.isSliderDown():
            self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(),
                          int(e.position().x())-8, max(1,self.width()-16)))

    def mouseReleaseEvent(self, e):
        self.setSliderDown(False)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        y = self.height()/2
        w = self.width()-16
        x = 8+w*(self.value()-self.minimum())/(self.maximum()-self.minimum())
        if self.colors:
            paint = QLinearGradient(8,y,w+8,y)
            for i,c in enumerate(self.colors):
                paint.setColorAt(i/(len(self.colors)-1),QColor(c))
            p.setBrush(paint)
        else:
            p.setBrush(QColor("#515157"))
        p.drawRoundedRect(QRectF(8,y-2,w,4),2,2)
        if not self.colors:
            p.setBrush(QColor("#389aff"))
            start = 8 if self.minimum()==0 else 8+w/2
            p.drawRoundedRect(QRectF(min(start,x),y-2,abs(x-start),4),2,2)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(x,y),7,7)
        p.end()


class Film(QListView):
    def __init__(self, grid):
        super().__init__()
        self.setObjectName("strip")
        self.setModel(grid.model())
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(False)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(116,86))
        self.setFixedHeight(86)
        self.setItemDelegate(Tile(self))
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)

    def wheelEvent(self, e):
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value()-(e.angleDelta().y() or e.angleDelta().x()))


class Tile(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        area = QRectF(option.rect).adjusted(5, 5, -5, -5)
        strip = self.parent().objectName() == "strip"
        image = area if strip else area.adjusted(0, 0, 0, -27)
        clip = QPainterPath()
        clip.addRoundedRect(image, 9, 9)
        painter.fillPath(clip, QColor("#2c2c2f"))
        pix = index.data(Qt.UserRole)
        if pix is not None:
            painter.setClipPath(clip)
            size = pix.size().scaled(image.size().toSize(), Qt.KeepAspectRatioByExpanding)
            target = QRectF(QPointF(), QSizeF(size))
            target.moveCenter(image.center())
            painter.drawPixmap(target, pix, QRectF(pix.rect()))
            painter.setClipping(False)
        if not strip:
            raw, fav, changed = index.data(Qt.UserRole+1) or (False,)*3
            if raw:
                badge = QRectF(image.left()+9, image.top()+9, 44, 21)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(10,10,14,174))
                painter.drawRoundedRect(badge,5,5)
                font = painter.font()
                font.setPixelSize(11)
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(Qt.white)
                painter.drawText(badge, Qt.AlignCenter, "RAW")
                painter.setFont(option.font)
            if fav:
                painter.drawPixmap(int(image.right()-30),int(image.bottom()-29), heart_pix())
            if changed:
                painter.setBrush(QColor("#42a2ff"))
                painter.setPen(Qt.white)
                painter.drawEllipse(image.bottomLeft()+QPointF(15,-15),4,4)
        painter.setBrush(Qt.NoBrush)
        selected = option.state & QStyle.State_Selected
        if selected:
            painter.setPen(QPen(QColor("#309aff"), 3))
            painter.drawRoundedRect(image.adjusted(-2,-2,2,2),10,10)
        if strip:
            painter.restore()
            return
        painter.setPen(QColor("#65afff" if selected else "#d7d7dc"))
        caption = option.fontMetrics.elidedText(index.data(), Qt.ElideMiddle, int(area.width()))
        painter.drawText(area, Qt.AlignBottom | Qt.AlignHCenter, caption)
        painter.restore()


class CurveEditor(QWidget):
    changed = Signal(dict)
    started = Signal()
    finished = Signal()
    colors = {"rgb": "#ededf2", "r": "#ff687b", "g": "#64da99", "b": "#62aaff"}

    def __init__(self):
        super().__init__()
        self.channel = "rgb"
        self.curves = {}
        self.active = None
        self.setFixedHeight(208)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip("Щелчок — добавить точку. Перетащите для правки. Правая кнопка — удалить.")

    def select(self, key):
        self.channel = key
        self.update()

    def commit(self, points):
        from engine import IDENTITY
        curves = self.curves.copy()
        if points == IDENTITY:
            curves.pop(self.channel, None)
        else:
            curves[self.channel] = points
        self.changed.emit(curves)

    def reset(self):
        from engine import IDENTITY
        self.commit(IDENTITY)

    def pos_for(self, x, y):
        return QPointF(9+x*(self.width()-18)/255, 9+(255-y)*(self.height()-18)/255)

    def coords(self, e):
        p = e.position()
        clamp = lambda v: min(255, max(0, round(v)))
        return [clamp((p.x()-9)*255/(self.width()-18)),
                clamp(255-(p.y()-9)*255/(self.height()-18))]

    def points(self):
        from engine import IDENTITY
        return self.curves.get(self.channel, IDENTITY)

    def mousePressEvent(self, e):
        pts = self.points().copy()
        i = min(range(len(pts)), key=lambda j: QLineF(e.position(), self.pos_for(*pts[j])).length())
        hit = QLineF(e.position(), self.pos_for(*pts[i])).length() < 10
        if e.button() == Qt.RightButton:
            if hit and 0 < i < len(pts)-1:
                pts.pop(i)
                self.commit(pts)
            return
        if e.button() != Qt.LeftButton:
            return
        self.started.emit()
        if not hit:
            x, y = self.coords(e)
            i = next(j for j, point in enumerate(pts) if point[0] >= x)
            if pts[i][0] != x:
                pts.insert(i, [x, y])
            else:
                pts[i] = [x, y]
            self.commit(pts)
        self.active = i
        self.update()

    def mouseMoveEvent(self, e):
        i = self.active
        pts = self.points().copy()
        if i is None or i >= len(pts):
            return
        x, y = self.coords(e)
        x = pts[i][0] if i in (0, len(pts)-1) else max(pts[i-1][0]+1, min(x, pts[i+1][0]-1))
        pts[i] = [x, y]
        self.commit(pts)

    def mouseReleaseEvent(self, e):
        if self.active is not None:
            self.active = None
            self.finished.emit()
            self.update()

    def paintEvent(self, event):
        import numpy as np
        from engine import curve_values
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#19191d"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 8, 8)
        p.setPen(QColor("#393940"))
        for v in np.linspace(0, 255, 5):
            p.drawLine(self.pos_for(0,v), self.pos_for(255,v))
            p.drawLine(self.pos_for(v,0), self.pos_for(v,255))
        p.setPen(QPen(QColor("#696971"), 1, Qt.DashLine))
        p.drawLine(self.pos_for(0,0), self.pos_for(255,255))
        color = QColor(self.colors[self.channel])
        p.setPen(QPen(color, 2))
        pts = self.points()
        values = curve_values(pts, np.arange(256))
        p.drawPolyline(QPolygonF([self.pos_for(x,y) for x,y in enumerate(values)]))
        for i, point in enumerate(pts):
            p.setBrush(color if i == self.active else QColor("#19191d"))
            p.drawEllipse(self.pos_for(*point), 4, 4)
        p.end()
