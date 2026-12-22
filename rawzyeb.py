import os
import sys
import json
import hashlib
from pathlib import Path
from functools import partial

os.environ.setdefault("OMP_NUM_THREADS", "4")
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer
from PIL.ImageQt import ImageQt
from engine import CONTROLS, DEFAULT, FORMATS, RAW, EXPORT, ext, decode, develop, export, thumbnail

from widgets import CurveEditor, STYLE, Tile, Film, Tone, box, label, icon, logo, button
from metadata import describe


class Events(QObject):
    done = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self.deliver, Qt.QueuedConnection)

    @Slot(object, object, object)
    def deliver(self, callback, data, error):
        callback(data, error)


class Job(QRunnable):
    def __init__(self, func, callback):
        super().__init__()
        self.events = QApplication.instance().events
        self.callback = callback
        self.func = func

    def run(self):
        try:
            result = self.func()
        except Exception as exc:
            self.events.done.emit(self.callback, None, str(exc) or type(exc).__name__)
        else:
            self.events.done.emit(self.callback, result, None)


class Canvas(QGraphicsView):
    cropped = Signal(list)
    fullscreen = Signal()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and not self.band.isVisible():
            self.fullscreen.emit()
            e.accept()
        else:
            super().mouseDoubleClickEvent(e)


    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.photo = self.scene().addPixmap(QPixmap())
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.auto = True
        self.band = QRubberBand(QRubberBand.Rectangle, self.viewport())

    def show_pic(self, pic):
        old = self.photo.boundingRect()
        self.photo.setPixmap(QPixmap.fromImage(ImageQt(pic)) if pic else QPixmap())
        self.setSceneRect(self.photo.boundingRect())
        if self.auto or old != self.sceneRect():
            self.fit()

    def fit(self):
        self.auto = True
        self.fitInView(self.photo, Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.auto:
            self.fit()

    def wheelEvent(self, e):
        self.auto = False
        factor = 1.2 if e.angleDelta().y() > 0 else 1/1.2
        if .01 < self.transform().m11()*factor < 40:
            self.scale(factor, factor)

    def mousePressEvent(self, e):
        if self.dragMode() == QGraphicsView.DragMode.NoDrag:
            self.start = e.position().toPoint()
            self.band.setGeometry(QRect(self.start, QSize()))
            self.band.show()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.band.isVisible():
            self.band.setGeometry(QRect(self.start, e.position().toPoint()).normalized())
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if not self.band.isVisible():
            return super().mouseReleaseEvent(e)
        self.band.hide()
        rect = self.photo.boundingRect()
        crop = self.mapToScene(self.band.geometry()).boundingRect().intersected(rect)
        if min(crop.width(), crop.height()) >= 4:
            self.cropped.emit([crop.left()/rect.width(), crop.top()/rect.height(),
                               crop.right()/rect.width(), crop.bottom()/rect.height()])


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RAWзъеб")
        self.setWindowIcon(logo())
        self.resize(1370, 880)
        self.setMinimumSize(900, 590)
        QPixmapCache.setCacheLimit(65536)
        self.settings = QSettings(QSettings.IniFormat, QSettings.UserScope, "RAWzyebPhoto", "RAWzyeb")
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.thumb_pool = QThreadPool(self)
        self.thumb_pool.setMaxThreadCount(2)
        self.worker = QThreadPool(self)
        self.worker.setMaxThreadCount(1)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.setAcceptDrops(True)
        self.folder = self.path = self.source = None
        self.files = []
        self.rows = []
        self.mode = self.generation = self.version = 0
        self.busy = False
        self.copied = None
        self.build_library()
        self.build_editor()
        for key, action in {
            "Ctrl+O": self.choose, "F11": self.toggle_fullscreen,
            "F5": lambda: self.open_folder(self.folder) if self.folder and not self.path else None,
            "Escape": self.escape, "Right": lambda: self.move_by(1), "Left": lambda: self.move_by(-1),
            "Ctrl+Z": lambda: self.undo(False), "Ctrl+Shift+Z": lambda: self.undo(True),
            "Ctrl+E": self.save_as, "Ctrl+D": self.favorite,
            "Space": self.toggle_panel, "Ctrl+Shift+C": self.copy_recipe, "Ctrl+Shift+V": self.apply_recipe,
        }.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
            if key in ("Right", "Left", "Space"):
                shortcut.setParent(self.stack.widget(1))
                shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        prev = self.settings.value("last", "")
        if prev and Path(prev).is_dir():
            self.open_folder(Path(prev))

    def build_library(self):
        main = box(horizontal=True, spacing=0, name="page")
        self.stack.addWidget(main.parentWidget())
        side = box(main, margin=15, name="side")
        side.parentWidget().setFixedWidth(235)
        brand = box(side, True)
        label(brand, "").setPixmap(logo().pixmap(44, 44))
        label(brand, "RAWзъеб", "title")
        brand.addStretch()
        side.addSpacing(15)
        label(side, "МЕДИАТЕКА", "section")
        self.counters = []
        self.nav = []
        self.names = ["Все фото", "Избранное", "RAW", "Изменённые"]
        for i, key in enumerate(("all", "fav", "raw", "edit")):
            self.nav.append(button(side, self.names[i], partial(self.filter_by, i), key, name="nav", check=True))
            counter = QLabel(self.nav[-1])
            counter.setObjectName("sub")
            counter.setGeometry(149,0,44,40)
            counter.setAttribute(Qt.WA_TransparentForMouseEvents)
            counter.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.counters.append(counter)
        self.nav[0].setChecked(True)
        label(side, "НЕДАВНИЕ ПАПКИ", "section")
        self.recent = box(side, spacing=3)
        self.recent_paths = json.loads(self.settings.value("recent", "[]"))
        self.show_recent()

        self.recursive = QCheckBox("С подпапками")
        self.recursive.clicked.connect(lambda: self.open_folder(self.folder) if self.folder else None)
        side.addWidget(self.recursive)
        side.addStretch()
        button(side, " Открыть папку", self.choose, "folder", "Ctrl+O", "primary")
        page = box(main, margin=19, spacing=12)
        bar = box(page, True)
        self.format_id = 0
        self.tabs = []
        tabs = box(bar,True,3,2,"tabs")
        for i,t in enumerate(("Все","RAW","JPEG")):
            tab = button(tabs,t,partial(self.set_format,i),name="tab",check=True)
            tab.setFixedWidth(58)
            self.tabs.append(tab)
        self.tabs[0].setChecked(True)
        bar.addStretch()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Поиск по имени")
        self.search.textChanged.connect(self.refresh)
        self.search.addAction(icon("search","#aaaab1"),QLineEdit.LeadingPosition)
        self.search.setMaximumWidth(270)
        self.sort = QComboBox()
        self.sort.addItems(["По имени", "Сначала новые", "Сначала старые"])
        self.sort.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.sort)
        bar.addWidget(self.search)
        top = box(page,True)
        top.setContentsMargins(5,9,5,0)
        self.heading = label(top, "Все фото", "title")
        top.addStretch()
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setRange(150,410)
        self.zoom.setValue(self.settings.value("tile",275,int))
        self.zoom.setFixedWidth(123)
        self.zoom.valueChanged.connect(self.layout_tiles)
        button(top,"",lambda:self.zoom.setValue(self.zoom.value()-45),"minus","Уменьшить","flat")
        top.addWidget(self.zoom)
        button(top,"",lambda:self.zoom.setValue(self.zoom.value()+45),"plus","Увеличить","flat")
        self.count = label(page,"","sub")
        self.count.setContentsMargins(6,0,0,4)
        welcome = box(page,spacing=15)
        self.welcome = welcome.parentWidget()
        welcome.addStretch()
        mark = label(welcome,"")
        mark.setPixmap(logo().pixmap(86,86))
        mark.setAlignment(Qt.AlignCenter)
        self.empty = label(welcome, "Откройте свои фотографии", "title")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        hint = label(welcome,"Перетащите снимок или папку в окно RAWзъеб","sub")
        hint.setAlignment(Qt.AlignCenter)
        actions = box(welcome,True)
        actions.addStretch()
        button(actions," Выбрать папку",self.choose,"folder","Ctrl+O","primary")
        actions.addStretch()
        welcome.addStretch()
        page.setStretch(page.count()-1, 1)
        grid = self.grid = QListWidget()
        page.addWidget(grid, 1)
        grid.hide()
        grid.setViewMode(QListView.IconMode)
        grid.setMovement(QListView.Static)
        grid.setResizeMode(QListView.Adjust)
        grid.setIconSize(QSize(208, 155))
        grid.setGridSize(QSize(228, 198))
        grid.setUniformItemSizes(True)
        grid.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        grid.setItemDelegate(Tile(grid))
        grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        grid.itemActivated.connect(lambda item: self.view(grid.row(item)))
        grid.verticalScrollBar().valueChanged.connect(self.queue_thumbs)
        foot = box(page, True)
        self.selection = label(foot, "", "sub")
        grid.currentRowChanged.connect(self.selected)
        foot.addStretch()
        label(foot, "Двойной щелчок открывает снимок", "sub")
        button(foot, "", self.favorite, "heart", "В избранное · Ctrl+D")

    def selected(self, row):
        name = self.rows[row].name if 0 <= row < len(self.rows) else ""
        self.selection.setText(self.fontMetrics().elidedText(name,Qt.ElideMiddle,280))

    def show_recent(self):
        while self.recent.count():
            self.recent.takeAt(0).widget().deleteLater()
        for path in self.recent_paths:
            p = Path(path)
            name = self.fontMetrics().elidedText(p.name or path, Qt.ElideMiddle, 137)
            b = button(self.recent, " "+name, partial(self.open_folder,p),"folder",path,"nav",True)
            b.setChecked(self.folder == p)
            b.setEnabled(p.is_dir())

    def set_format(self, i):
        if i==2 and self.mode==2:
            self.filter_by(0)
        self.format_id = i
        for n,b in enumerate(self.tabs):
            b.setChecked(i==n)
        self.refresh()

    def layout_tiles(self, *_):
        if not hasattr(self,"grid") or self.path:
            return
        w = max(120,self.grid.viewport().width())
        cols = max(1,round(w/self.zoom.value()))
        cell = w//cols
        size = QSize(cell, int(cell*.70)+32)
        if self.grid.gridSize()!=size:
            self.grid.setGridSize(size)
            self.grid.doItemsLayout()
        self.queue_thumbs()

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку", str(self.folder or Path.home()))
        if folder:
            self.open_folder(Path(folder))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and e.mimeData().urls()[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.open_folder(Path(e.mimeData().urls()[0].toLocalFile()))

    def open_folder(self, path):
        target = path if path.is_file() else None
        folder = target.parent if target else path
        if not folder.is_dir():
            return
        self.leave()
        self.folder = folder
        self.settings.setValue("last", str(folder))

        self.recent_paths = [str(folder)] + [p for p in self.recent_paths if p!=str(folder)][:3]
        self.settings.setValue("recent",json.dumps(self.recent_paths))
        self.show_recent()
        self.files = []
        self.set_format(0)
        self.search.clear()
        self.filter_by(0)
        self.empty.setText("Загрузка…")
        self.scan_id = token = object()
        recursive = self.recursive.isChecked()

        def scan():
            files = []
            for root, dirs, names in os.walk(folder):
                if token is not self.scan_id:
                    return []
                for name in names:
                    p = Path(root) / name
                    if ext(p) in FORMATS and not name.startswith("."):
                        try:
                            files.append((p, p.stat().st_mtime_ns))
                        except OSError:
                            continue
                if not recursive:
                    break
                dirs[:] = [d for d in dirs if not d.startswith(".")]
            return files

        def ready(files, error):
            if token is self.scan_id:
                self.files = files or []
                self.refresh()
                if target and target in self.rows:
                    self.view(self.rows.index(target))
                    self.set_photo_fullscreen(True)
                elif error:
                    self.empty.setText(error)
        self.pool.start(Job(scan, ready), 2)

    def filter_by(self, mode):
        if mode==2 and self.format_id==2:
            self.set_format(0)
        self.mode = mode
        for i, b in enumerate(self.nav):
            b.setChecked(mode == i)
        self.heading.setText(self.names[mode])
        self.refresh()

    def key(self, path):
        return "photos/" + hashlib.sha256(os.fsencode(path)).hexdigest()

    def record(self, path):
        return json.loads(self.settings.value(self.key(path), "{}"))

    def refresh(self, *_):
        self.generation += 1
        self.thumb_pool.clear()
        self.rows = []
        self.grid.clear()
        self.pending = set()
        self.records = {}
        order = self.sort.currentIndex()
        query = self.search.text().casefold()
        counts = [0]*4
        self.stamps = dict(self.files)
        for p, stamp in sorted(self.files, key=lambda pair: pair[1] if order else pair[0].name.casefold(),
                               reverse=order == 1):
            record = self.record(p)
            fav = record.get("fav",False)
            raw = ext(p) in RAW
            flags = (True,fav,raw,"edits" in record)
            for n,flag in enumerate(flags):
                counts[n] += int(flag)
            if not flags[self.mode] or query not in p.name.casefold():
                continue
            if self.format_id==1 and not raw or self.format_id==2 and ext(p) not in ("jpeg","jpg","jpe"):
                continue
            self.rows.append(p)
            self.records[p] = record
            item = QListWidgetItem(p.name)
            item.setData(Qt.UserRole+1,(raw,fav,"edits" in record))
            item.setToolTip(str(p))
            item.setTextAlignment(Qt.AlignCenter)
            self.grid.addItem(item)
        self.grid.setVisible(bool(self.rows))
        self.welcome.setVisible(not self.rows)
        self.empty.setText("Нет подходящих фотографий" if self.folder else "Перетащите сюда папку или фотографию")
        for counter, n in zip(self.counters,counts):
            counter.setText(str(n))
        folder = self.folder.name if self.folder else ""
        self.count.setText(f"Снимков  {len(self.rows)}     ·     {self.fontMetrics().elidedText(folder,Qt.ElideMiddle,360)}")
        QTimer.singleShot(0, self.layout_tiles)

    def queue_thumbs(self, *_):
        if not self.rows or not hasattr(self,"pending"):
            return
        grid = self.grid
        cols = max(1, grid.viewport().width() // grid.gridSize().width())
        start = max(0, grid.verticalScrollBar().value() // grid.gridSize().height() - 1)*cols
        end = start + cols * (4 + grid.height() // grid.gridSize().height())
        if self.path:
            start = max(0,self.film.horizontalScrollBar().value()//116-3)
            end = start+max(16,self.width()//116+7)
        for i in tuple(self.pending):
            if i < start-60 or i >= end+60:
                self.pending.remove(i)
                grid.item(i).setData(Qt.UserRole, None)
        for i in range(start, min(end, len(self.rows))):
            if i in self.pending:
                continue
            self.pending.add(i)
            p = self.rows[i]
            edits = self.records[p].get("edits", DEFAULT)
            key = f"{p}:{self.stamps[p]}:{edits}"
            cached = QPixmapCache.find(key)
            if cached is not None:
                grid.item(i).setData(Qt.UserRole,cached)
                continue
            def done(pic, error, index=i, generation=self.generation, cache_key=key):
                if generation == self.generation and index in self.pending:
                    item = grid.item(index)
                    if error:
                        item.setToolTip(error)
                        item.setText("⚠  " + item.text())
                    else:
                        pix = QPixmap.fromImage(ImageQt(pic))
                        QPixmapCache.insert(cache_key,pix)
                        item.setData(Qt.UserRole,pix)
            self.thumb_pool.start(Job(partial(thumbnail, p, self.records[p].get("edits", DEFAULT)), done))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "grid"):
            QTimer.singleShot(0, self.layout_tiles)

    def favorite(self):
        index = self.grid.currentRow()
        if not self.path and index < 0:
            return
        p = self.path or self.rows[index]
        record = self.record(p)
        record["fav"] = not record.get("fav")
        self.settings.setValue(self.key(p), json.dumps(record))
        if self.path:
            self.update_heart()
        else:
            self.refresh()
            if p in self.rows:
                self.grid.setCurrentRow(self.rows.index(p))



    def build_editor(self):
        main = box(spacing=0, name="page")
        self.stack.addWidget(main.parentWidget())
        bar = box(main, True, 14, name="bar")
        button(bar, " Все фото", self.leave, "left", "Esc", "flat")
        button(bar, "", lambda: self.undo(False), "undo", "Отменить · Ctrl+Z", "flat")
        button(bar, "", lambda: self.undo(True), "redo", "Вернуть · Ctrl+Shift+Z", "flat")
        bar.addStretch()
        head = box(bar,spacing=1)
        self.filename = label(head, "", "file")
        self.date = label(head, "", "sub")
        for field in (self.filename,self.date):
            field.setAlignment(Qt.AlignCenter)
        bar.addStretch()
        self.heart = button(bar, "", self.favorite, "heart", "Избранное · Ctrl+D", "flat", True)
        button(bar,"",self.info,"info","О снимке","flat")
        button(bar,"",self.toggle_fullscreen,"expand","Полный экран · F11","flat")
        self.panel_btn = button(bar, " Править", self.toggle_panel, "edit", "Пробел", "primary")
        self.panel_btn.setMinimumWidth(109)
        self.output = button(bar, " Экспорт", self.save_as, "out", "Ctrl+E")
        body = box(main, True, spacing=0)
        main.setStretch(1, 1)
        stage = box(body,spacing=0,name="stage")
        image = box(stage,True,margin=10,spacing=0)
        stage.setStretch(0,1)
        self.canvas = Canvas()
        self.canvas.cropped.connect(self.crop)
        self.canvas.fullscreen.connect(self.toggle_fullscreen)
        self.photo_fullscreen = False
        self.image_layout = image
        self.prev = button(image,"",lambda:self.move_by(-1),"left","Назад","flat")
        image.addWidget(self.canvas,1)
        self.next = button(image,"",lambda:self.move_by(1),"right","Вперёд","flat")
        footer = box(stage, True, 9)
        self.before = button(footer, " До / после", self.render, "compare", "Показать оригинал", "flat", True)
        self.status = label(footer, "", "sub")
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.status.setAlignment(Qt.AlignCenter)
        footer.setStretch(1,1)
        button(footer, "Вписать", self.canvas.fit,"fit",name="flat")
        button(footer, "100%", self.full_size,"actual",name="flat")
        strip = box(stage,True,10,4,"film")
        button(strip,"",lambda:self.move_by(-1),"left","Назад","flat")
        self.film = Film(self.grid)
        self.film.clicked.connect(lambda idx:self.view(idx.row()) if idx.row()!=self.index else None)
        self.film.horizontalScrollBar().valueChanged.connect(self.queue_thumbs)
        strip.addWidget(self.film,1)
        button(strip,"",lambda:self.move_by(1),"right","Далее","flat")
        self.chrome = [bar.parentWidget(), footer.parentWidget(), strip.parentWidget(),
                       self.prev, self.next]
        self.scroll = QScrollArea()
        self.scroll.setFixedWidth(328)
        body.addWidget(self.scroll)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel = box(margin=16, spacing=7, name="inspector")
        self.scroll.setWidget(panel.parentWidget())
        self.scroll.hide()
        tools = box(panel, True, spacing=4)
        self.crop_btn = button(tools," Обрезка",self.crop_mode,"crop","Выделите область мышью","flat",True)
        button(tools," Поворот",lambda:self.change(turn=(self.edits["turn"]+1)%4),"turn","Повернуть","flat")
        self.hist = label(panel, "")
        self.hist.setFixedSize(282,94)
        self.sliders = {}
        for k, title, limit in CONTROLS:
            if k in ("ev", "temp", "sharp"):
                name,key = {"ev":("Свет","sun"),"temp":("Цвет","color"),"sharp":("Детали","detail")}[k]
                fold = button(panel," "+name,lambda:None,key,name="fold",check=True)
                fold.setIcon(icon(key,"#409cff"))
                arrow = QLabel(fold)
                arrow.move(253,10)
                arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
                section = box(panel,spacing=5)
                def expand(opened,area=section.parentWidget(),indicator=arrow):
                    area.setVisible(opened)
                    indicator.setPixmap(icon("down" if opened else "right","#a2a3aa").pixmap(15,15))
                fold.toggled.connect(expand)
                fold.setChecked(True)
                if k=="sharp":
                    fold.setChecked(False)
            row = box(section, True)
            label(row, title)
            row.addStretch()
            value = label(row, "0", "sub")
            slider = Tone(k)
            slider.setAccessibleName(title)
            slider.setRange(-limit if k != "sharp" else 0, limit)
            slider.setFixedHeight(17)
            section.addWidget(slider)
            self.sliders[k] = (slider, value)
            slider.sliderPressed.connect(self.start_edit)
            slider.sliderReleased.connect(self.finish_edit)
            slider.valueChanged.connect(partial(self.adjust, k))
        curves = button(panel, " Кривые", lambda: None, "slide", name="fold", check=True)
        curves.setIcon(icon("slide", "#409cff"))
        area = box(panel, spacing=5)
        curves.toggled.connect(area.parentWidget().setVisible)
        curves.setChecked(True)
        channels = box(area, True, spacing=4)
        self.curve = CurveEditor()
        self.channel_group = QButtonGroup(self)
        for key, title in zip(("rgb","r","g","b"), ("Общая","Красный","Зелёный","Синий")):
            tab = button(channels, key.upper(), partial(self.curve.select, key),
                         tip=title, name="tab", check=True)
            tab.setStyleSheet(f"color: {self.curve.colors[key]}; font-weight: bold;")
            self.channel_group.addButton(tab)
            tab.setChecked(key == "rgb")
        button(channels, "", self.curve.reset, "reset", "Сбросить канал", "flat")
        area.addWidget(self.curve)
        label(area, "Щелчок — точка · ПКМ — удалить", "sub")
        self.curve.started.connect(self.start_edit)
        self.curve.finished.connect(self.finish_edit)
        self.curve.changed.connect(lambda values: self.change(curves=values))
        panel.addStretch()
        recipe = box(panel, True)
        button(recipe,"Копировать",self.copy_recipe,"copy",tip="Скопировать настройки без геометрии · Ctrl+Shift+C")
        self.paste = button(recipe,"Применить",self.apply_recipe,"paste",tip="Применить настройки · Ctrl+Shift+V")
        self.paste.setEnabled(False)
        button(panel, "Сбросить правки", lambda: self.change(**DEFAULT), "reset")
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.render)
        self.edits = DEFAULT.copy()
        self.drag = None

    def copy_recipe(self):
        if self.source:
            self.copied = {key:self.edits[key] for key,_,_ in CONTROLS}
            self.copied["curves"] = self.edits["curves"]
            self.paste.setEnabled(True)
            QToolTip.showText(self.status.mapToGlobal(QPoint(0,0)), "Настройки скопированы", self.status)

    def apply_recipe(self):
        if self.source and self.copied:
            self.change(**self.copied)

    def toggle_fullscreen(self):
        if self.path:
            self.set_photo_fullscreen(not self.photo_fullscreen)
        elif self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def set_photo_fullscreen(self, enabled):
        if enabled == self.photo_fullscreen:
            return
        if enabled:
            self.restore_maximized = self.isMaximized()
            self.restore_panel = not self.scroll.isHidden()
            if self.restore_panel:
                self.toggle_panel()
        self.photo_fullscreen = enabled
        for widget in self.chrome:
            widget.setVisible(not enabled)
        margin = 0 if enabled else 10
        self.image_layout.setContentsMargins(*([margin]*4))
        self.canvas.setStyleSheet("background: black;" if enabled else "")
        self.canvas.auto = True
        if enabled:
            self.showFullScreen()
        else:
            self.showMaximized() if self.restore_maximized else self.showNormal()
            if self.restore_panel:
                self.toggle_panel()
        self.canvas.setFocus()
        self.canvas.fit()

    def toggle_panel(self):
        if self.photo_fullscreen:
            self.set_photo_fullscreen(False)
            if not self.scroll.isHidden():
                return
        self.scroll.setVisible(self.scroll.isHidden())
        editing = not self.scroll.isHidden()
        self.panel_btn.setText(" Готово" if editing else " Править")
        self.prev.setVisible(not editing)
        self.next.setVisible(not editing)
        if not editing and self.crop_btn.isChecked():
            self.crop_btn.click()

    def info(self):
        if self.path:
            msg = QMessageBox(self)
            msg.setWindowTitle("О снимке")
            msg.setTextFormat(Qt.PlainText)
            msg.setText(self.path.name)
            msg.setInformativeText(self.date.text()+"\n"+self.details+"\n"+str(self.path))
            msg.exec()

    def update_heart(self):
        fav = bool(self.record(self.path).get("fav"))
        self.heart.setChecked(fav)
        self.heart.setIcon(icon("heart", "#ff6484" if fav else "#eeeeee", filled=fav))
        tip = ("Убрать из избранного" if fav else "В избранное") + " · Ctrl+D"
        self.heart.setToolTip(tip)
        self.heart.setAccessibleName(tip)

    def escape(self):
        if self.crop_btn.isChecked():
            self.crop_btn.click()
        elif self.photo_fullscreen:
            self.set_photo_fullscreen(False)
        elif self.isFullScreen():
            self.showNormal()
        else:
            self.leave()

    def leave(self):
        if not self.path:
            return
        self.set_photo_fullscreen(False)
        old = self.path
        self.version += 1
        self.worker.clear()
        self.path = self.source = None
        if not self.scroll.isHidden():
            self.toggle_panel()
        self.canvas.show_pic(None)
        self.stack.setCurrentIndex(0)
        self.refresh()
        if old in self.rows:
            self.grid.setCurrentRow(self.rows.index(old))
            self.grid.scrollToItem(self.grid.currentItem())
            self.grid.setFocus()

    def move_by(self, step):
        if self.path:
            index = self.index + step
            if 0 <= index < len(self.rows):
                self.view(index)

    def view(self, index):
        self.want_full = False
        self.delay.stop()
        self.index = index
        self.path = self.rows[index]
        self.stack.setCurrentIndex(1)
        self.canvas.setFocus()
        current = self.grid.model().index(index,0)
        self.film.setCurrentIndex(current)
        self.film.scrollTo(current,QAbstractItemView.PositionAtCenter)
        self.queue_thumbs()
        self.prev.setEnabled(index>0)
        self.next.setEnabled(index<len(self.rows)-1)
        self.date.clear()
        self.details = ""
        self.canvas.auto = True
        self.filename.setText(self.fontMetrics().elidedText(self.path.name, Qt.ElideMiddle, 225))
        self.filename.setToolTip(str(self.path))
        self.status.setText("Загрузка…")
        self.canvas.show_pic(None)
        self.hist.clear()
        self.update_heart()
        self.edits = DEFAULT | self.record(self.path).get("edits", {})
        self.history, self.future = [], []
        self.drag = None
        self.sync()
        self.load_source(1800)

    def load_source(self, limit):
        self.version += 1
        token = self.version
        self.source = None
        self.status.setText("Загрузка…")
        self.output.setEnabled(False)
        self.scroll.setEnabled(False)
        self.worker.clear()

        def loaded(data, error):
            if token != self.version:
                return
            if error:
                self.status.setText("Не удалось открыть снимок")
                QMessageBox.warning(self, "RAWзъеб", error)
                return
            self.source, (date,self.details) = data
            self.date.setText(date)
            self.limit = limit
            self.output.setEnabled(not self.busy)
            self.scroll.setEnabled(True)
            self.render()
        path = self.path
        def read():
            return decode(path,limit),describe(path)
        self.worker.start(Job(read, loaded))

    def full_size(self):
        if not self.source:
            return
        self.canvas.auto = False
        self.canvas.resetTransform()
        self.want_full = True
        if self.limit:
            self.load_source(0)

    def render(self):
        if not self.source:
            return
        self.version += 1
        token = self.version
        self.worker.clear()
        edits = DEFAULT if self.before.isChecked() else self.edits

        def done(pic, error):
            if token != self.version:
                return
            if error:
                self.status.setText(error[:45])
                return
            self.canvas.show_pic(pic)
            if not self.limit and self.want_full:
                self.canvas.auto = False
                self.canvas.resetTransform()
                self.want_full = False
            status = f"{self.index+1} из {len(self.rows)}    ·    {self.details}"
            if self.crop_btn.isChecked():
                status = "Выделите область мышью   ·   Esc для отмены"
            self.status.setToolTip(status)
            self.status.setText(self.status.fontMetrics().elidedText(status,Qt.ElideRight,self.status.width()))
            self.histogram(pic)
            if not self.before.isChecked():
                pix = self.canvas.photo.pixmap().scaled(440,340,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                self.grid.item(self.index).setData(Qt.UserRole,pix)
        self.worker.start(Job(partial(develop, self.source, edits), done))

    def histogram(self, pic):
        hist = pic.histogram()[:768]
        pix = QPixmap(self.hist.size())
        pix.fill(QColor("#19191c"))
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#343439"))
        for x in (70,141,212):
            painter.drawLine(x,0,x,94)
        peak = max(1,sorted(hist)[-10])
        painter.setPen(Qt.NoPen)
        for k,col in enumerate(("#ff5868","#56ef9d","#469eff")):
            painter.setBrush(QColor(col))
            painter.setOpacity(.55)
            curve = QPainterPath(QPointF(0,94))
            for x in range(256):
                h = min(90,85*(hist[256*k+x]/peak)**.65)
                curve.lineTo(x*281/255,94-h)
            curve.lineTo(281,94)
            painter.drawPath(curve)
        painter.end()
        self.hist.setPixmap(pix)

    def crop_mode(self):
        active = self.crop_btn.isChecked()
        self.before.setEnabled(not active)
        if not active:
            self.canvas.band.hide()
            self.render()
        self.canvas.setDragMode(QGraphicsView.DragMode.NoDrag if active else QGraphicsView.DragMode.ScrollHandDrag)
        if active:
            self.before.setChecked(False)
            self.render()
            self.canvas.fit()

    def crop(self, region):
        if self.before.isChecked():
            return
        x, y, r, b = region
        for _ in range(self.edits["turn"]):
            x, y, r, b = y, 1-r, b, 1-x
        a, c, u, v = self.edits["crop"] or [0, 0, 1, 1]
        self.change(crop=[a+x*(u-a), c+y*(v-c), a+r*(u-a), c+b*(v-c)])

    def start_edit(self):
        self.drag = self.edits.copy()

    def finish_edit(self):
        if self.drag is not None and self.drag != self.edits:
            self.history.append(self.drag)
        self.drag = None

    def adjust(self, key, value):
        self.change(**{key:value})

    def change(self, **updates):
        new = self.edits | updates
        if new == self.edits or not self.source:
            return
        if self.drag is None:
            self.history.append(self.edits)
        self.future.clear()
        self.edits = new
        self.persist()

    def undo(self, reverse):
        if not self.source:
            return
        stack, other = (self.future, self.history) if reverse else (self.history, self.future)
        if stack:
            other.append(self.edits)
            self.edits = stack.pop()
            self.persist()

    def sync(self):
        self.before.setChecked(False)
        self.crop_btn.setChecked(False)
        self.before.setEnabled(True)
        self.canvas.band.hide()
        self.canvas.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.curve.curves = self.edits["curves"]
        self.curve.update()
        for k, (s, v) in self.sliders.items():
            n = self.edits[k]
            with QSignalBlocker(s):
                s.setValue(n)
            v.setText(f"{n/10:+.1f} EV" if k == "ev" else f"{n:+d}")

    def persist(self):
        self.sync()
        record = self.record(self.path)
        if self.edits == DEFAULT:
            record.pop("edits", None)
        else:
            record["edits"] = self.edits
        self.settings.setValue(self.key(self.path), json.dumps(record))
        self.records[self.path] = record
        self.delay.start(55)

    def save_as(self):
        if not self.path or self.busy or not self.source:
            return
        dest, fmt = QFileDialog.getSaveFileName(self, "Экспорт", str(self.path.with_name(self.path.stem+"-RAWзъеб")),
                                                "JPEG (*.jpg *.jpeg);;PNG (*.png);;TIFF 16 бит (*.tif *.tiff);;WebP (*.webp)")
        if not dest:
            return
        target = Path(dest)
        if ext(target) not in EXPORT:
            target = Path(dest + "." + fmt.split("*.")[1].split()[0].strip(")"))
            if target.exists():
                QMessageBox.warning(self, "RAWзъеб", "Файл уже существует. Выберите другое имя.")
                return
        self.busy = True
        self.output.setEnabled(False)
        self.output.setText("Экспорт…")

        def finished(_, error):
            self.busy = False
            self.output.setEnabled(bool(self.source))
            self.output.setText(" Экспорт")
            if error:
                QMessageBox.warning(self, "RAWзъеб", error)
            else:
                QMessageBox.information(self, "Снимок сохранён", str(target))
                if target.is_file() and (target.parent == self.folder or target in self.stamps):
                    files = dict(self.files)
                    files[target] = target.stat().st_mtime_ns
                    self.files = list(files.items())
                    if not self.path:
                        self.refresh()
        self.pool.start(Job(partial(export, self.path, target, self.edits), finished), 1)

    def closeEvent(self, e):
        if self.busy:
            e.ignore()
            return
        self.scan_id = None
        self.version += 1
        self.generation += 1
        self.delay.stop()
        self.thumb_pool.clear()
        self.pool.clear()
        self.worker.clear()
        self.settings.setValue("tile", self.zoom.value())
        self.settings.sync()
        super().closeEvent(e)


def create_app():
    QCoreApplication.setApplicationName("rawzyeb-photo")
    app = QApplication(["rawzyeb-photo", *sys.argv[1:]])
    app.setApplicationDisplayName("RAWзъеб")
    app.setDesktopFileName("rawzyeb-photo")
    app.setWindowIcon(logo())
    if sys.platform == "win32" and app.platformName() == "offscreen":
        fonts = Path(os.environ["WINDIR"]) / "Fonts"
        for name in ("segoeui.ttf", "segoeuib.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / name))
        app.setFont(QFont("Segoe UI"))
    app.events = Events()
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in [(QPalette.Window, "#28282b"), (QPalette.Base, "#1c1c1e"),
                        (QPalette.Button, "#38383d"), (QPalette.Text, "#eeeeee"),
                        (QPalette.WindowText, "#eeeeee"), (QPalette.ButtonText, "#ffffff"),
                        (QPalette.Highlight, "#087bf5")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app


if __name__ == "__main__":
    app = create_app()
    window = Window()
    window.show()
    if len(sys.argv) > 1:
        window.open_folder(Path(sys.argv[1]).resolve())
    sys.exit(app.exec())
