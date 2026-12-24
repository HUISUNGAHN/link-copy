"""다운로드 대기열: 동시 4건, 시작 간격 4초, 403 자동 재시도, 봇 확인 후 3분 대기, 네트워크 설정 반영."""
from __future__ import annotations

import collections
import os
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from . import db, engine, net, options, paths, urls
from .proc import Runner

MAX_CONCURRENT = 4
START_STAGGER_S = 4.0
BOT_COOLDOWN_S = 180.0
MAX_ATTEMPTS = 3            # 403: 처음 + 재시도 2번
RETRY_DELAY_S = 3.0         # 3초, 6초
PROGRESS_INTERVAL_S = 0.5
MIN_FREE_BYTES = 300 * 1024 * 1024
TITLE_FILE = "title.txt"
THUMB_URL_FILE = "thumbnail_url.txt"
_SKIP_SUFFIXES = {".part", ".ytdl", ".txt", ".jpg", ".jpeg", ".png", ".webp"}


class _Job:
    def __init__(self, item: db.Item):
        self.item = item
        self.runner: Runner | None = None
        self.attempt = 0
        self.lines: collections.deque[str] = collections.deque(maxlen=60)
        self.last_write = 0.0
        self.stop_reason: str | None = None  # "cancel" | "pause"
        self.title_applied = item.title is not None
        self.thumb_applied = bool(item.thumbnail_path)


def find_output(work: Path, media_type: str) -> Path | None:
    """작업 폴더에서 완성된 파일 하나 (임시·이미지·정보 파일 제외, 가장 큰 것)"""
    if not work.exists():
        return None
    files = [
        f for f in work.iterdir()
        if f.is_file() and f.suffix.lower() not in _SKIP_SUFFIXES and ".temp." not in f.name
        and not f.name.endswith(".part") and f.name not in (TITLE_FILE, THUMB_URL_FILE)
    ]
    if media_type == options.AUDIO:
        mp3 = [f for f in files if f.suffix.lower() == ".mp3"]
        files = mp3 or files
    return max(files, key=lambda f: f.stat().st_size) if files else None


def unique_path(folder: Path, name: str) -> Path:
    """같은 이름이 있으면 "제목 (2).mp4"처럼 바꾼다"""
    target = folder / name
    stem, suffix = target.stem, target.suffix
    n = 2
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


def _first_line(f: Path) -> str | None:
    try:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip():
                return line.strip()
    except OSError:
        pass
    return None


class DownloadManager(QObject):
    itemChanged = Signal(int)       # 항목 하나의 상태·진행률이 바뀜
    listChanged = Signal()          # 추가·삭제
    message = Signal(str)           # 화면 아래 안내
    completed = Signal(int)         # 다운로드 성공 (트레이 알림)
    stateChanged = Signal()         # Wi-Fi 대기·봇 확인 대기 상태

    def __init__(self, database: db.Database, settings, eng: engine.Engine,
                 policy: net.NetworkPolicy, fetcher: net.Fetcher, parent=None):
        super().__init__(parent)
        self.db = database
        self.settings = settings
        self.engine = eng
        self.policy = policy
        self.fetcher = fetcher
        self.jobs: dict[int, _Job] = {}
        self.progress: dict[int, float] = {}
        self.cooldown_until = 0.0
        self.waiting_for_network = False
        self._last_start = 0.0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.schedule)
        policy.changed.connect(self._on_network_changed)
        fetcher.thumbnailReady.connect(self._on_thumbnail)
        eng.updateFinished.connect(lambda *_: self.schedule())
        self.db.reset_running()

    # ---- 요청 ----

    def enqueue(self, url: str, title: str | None, media_type: str,
                resolution: int | None, sample_rate: int | None) -> int:
        item_id = self.db.insert(url, title or None, media_type,
                                 resolution if media_type == options.VIDEO else None,
                                 sample_rate if media_type == options.AUDIO else None)
        # YouTube 링크는 영상 ID로 썸네일을 바로 받는다 (YouTube에 추가 요청 없음)
        self.fetcher.fetch_thumbnail(item_id, urls.thumbnail_url(url))
        self.listChanged.emit()
        self.schedule()
        return item_id

    def retry(self, item_id: int) -> None:
        item = self.db.get(item_id)
        if not item or item.id in self.jobs:
            return
        self.db.requeue(item_id)
        self.itemChanged.emit(item_id)
        self.schedule()

    def delete(self, ids: list[int]) -> None:
        """리스트에서만 지운다. 진행 중이면 취소한다. 저장된 파일은 남긴다."""
        for i in ids:
            job = self.jobs.get(i)
            if job:
                job.stop_reason = "cancel"
                if job.runner:
                    job.runner.kill()
                else:
                    self._release(i)
            self.progress.pop(i, None)
            net.delete_thumbnail(i)
            if i not in self.jobs:
                shutil.rmtree(paths.work_dir(i), ignore_errors=True)
        self.db.delete(ids)
        self.listChanged.emit()
        self.schedule()

    def refresh(self) -> int:
        """파일이 지워진 완료 항목을 리스트에서 뺀다. 지운 개수를 돌려준다."""
        gone = []
        for item in self.db.completed():
            try:
                exists = bool(item.output_path) and Path(item.output_path).exists()
            except OSError:
                exists = True  # 확인할 수 없으면 지우지 않는다
            if not exists:
                gone.append(item.id)
        if gone:
            for i in gone:
                net.delete_thumbnail(i)
            self.db.delete(gone)
            self.listChanged.emit()
        self.schedule()
        return len(gone)

    def running_count(self) -> int:
        return len(self.jobs)

    def in_cooldown(self) -> bool:
        return self.cooldown_until > time.time()

    def shutdown(self) -> None:
        """앱 종료: 진행 중인 것은 멈추고 다음에 이어받는다"""
        for job in list(self.jobs.values()):
            job.stop_reason = "pause"
            if job.runner:
                job.runner.kill()
        for i in list(self.jobs):
            self.db.update(i, status=db.QUEUED)

    # ---- 대기열 ----

    def schedule(self) -> None:
        now = time.time()
        allowed = self.policy.allowed()
        if self.waiting_for_network != (not allowed):
            self.waiting_for_network = not allowed
            self.stateChanged.emit()
        if not allowed:
            return
        if self.cooldown_until > now:
            self._timer.start(int((self.cooldown_until - now) * 1000) + 200)
            return
        if self.engine.busy:
            return  # 업데이트가 끝나면 다시 부른다
        while len(self.jobs) < MAX_CONCURRENT:
            item = self.db.next_queued(set(self.jobs))
            if not item:
                return
            # 24시간마다, 진행 중인 다운로드가 없을 때 yt-dlp를 먼저 업데이트
            if not self.jobs and self.engine.update_due() and self.engine.available():
                self.engine.update(manual=False)
                return
            wait = START_STAGGER_S - (now - self._last_start)
            if self.jobs and wait > 0:
                self._timer.start(int(wait * 1000) + 50)
                return
            self._start(item)
            now = time.time()

    def _target_dir(self, media_type: str) -> Path:
        d = self.settings.audio_dir() if media_type == options.AUDIO else self.settings.video_dir()
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _start(self, item: db.Item, job: _Job | None = None) -> None:
        if not self.engine.available():
            self._fail(item.id, "다운로드 엔진(yt-dlp)이 없어요. 설정 → 다운로드 엔진에서 확인해 주세요", "yt-dlp not found")
            return
        work = paths.work_dir(item.id)
        work.mkdir(parents=True, exist_ok=True)
        try:
            free = min(shutil.disk_usage(work).free, shutil.disk_usage(self._target_dir(item.media_type)).free)
        except OSError:
            free = MIN_FREE_BYTES
        if free < MIN_FREE_BYTES:
            self._fail(item.id, "저장 공간이 부족해요 (300MB 이상 필요)", "not enough space")
            return
        (work / TITLE_FILE).unlink(missing_ok=True)
        (work / THUMB_URL_FILE).unlink(missing_ok=True)

        job = job or _Job(item)
        job.stop_reason = None
        self.jobs[item.id] = job
        self._last_start = time.time()
        self.db.update(item.id, status=db.RUNNING, error=None, error_detail=None, finished_at=None)
        self.progress[item.id] = self.progress.get(item.id, 0.0)
        self.itemChanged.emit(item.id)

        args = [str(engine.ytdlp_path()), *options.ytdlp_args(item.media_type, item.resolution, item.sample_rate),
                *engine.runtime_args(),
                "-o", str(work / "%(title).150B.%(ext)s"),
                # 별도 정보 조회 없이, 다운로드를 시작할 때 제목·썸네일 주소를 파일로 남긴다 (요청 수 절반)
                "--print-to-file", "video:title", str(work / TITLE_FILE),
                "--print-to-file", "video:thumbnail", str(work / THUMB_URL_FILE),
                "--", item.url]
        runner = Runner(args, cwd=str(work), parent=self)
        job.runner = runner
        runner.line.connect(lambda line, i=item.id: self._on_line(i, line))
        runner.finished.connect(lambda code, i=item.id: self._on_finished(i, code))
        runner.start()

    def _apply_info_files(self, job: _Job) -> None:
        work = paths.work_dir(job.item.id)
        if not job.title_applied and (work / TITLE_FILE).exists():
            t = _first_line(work / TITLE_FILE)
            if t:
                job.title_applied = True
                job.item.title = t
                self.db.update(job.item.id, title=t)
                self.itemChanged.emit(job.item.id)
        if not job.thumb_applied and (work / THUMB_URL_FILE).exists():
            job.thumb_applied = True
            u = _first_line(work / THUMB_URL_FILE)
            if u and u != "NA" and not net.thumbnail_file(job.item.id).exists():
                self.fetcher.fetch_thumbnail(job.item.id, u)

    def _on_line(self, item_id: int, line: str) -> None:
        job = self.jobs.get(item_id)
        if not job:
            return
        value = options.parse_progress(line)
        if value is None:
            if line.strip():
                job.lines.append(line)
            return
        now = time.time()
        if now - job.last_write >= PROGRESS_INTERVAL_S:
            job.last_write = now
            self._apply_info_files(job)
            self.progress[item_id] = value
            self.db.update(item_id, progress=value)
            self.itemChanged.emit(item_id)

    def _release(self, item_id: int) -> None:
        self.jobs.pop(item_id, None)
        QTimer.singleShot(0, self.schedule)

    def _on_finished(self, item_id: int, code: int) -> None:
        job = self.jobs.get(item_id)
        if not job:
            return
        job.runner = None
        work = paths.work_dir(item_id)
        if job.stop_reason == "cancel":
            self._release(item_id)
            shutil.rmtree(work, ignore_errors=True)
            return
        if job.stop_reason == "pause":
            # 받던 부분(.part)은 남겨 두고 대기열로 → 다시 받을 때 이어받기
            self._release(item_id)
            if self.db.get(item_id):
                self.db.update(item_id, status=db.QUEUED)
                self.itemChanged.emit(item_id)
            return
        self._apply_info_files(job)
        raw = "\n".join(job.lines)
        if code == 0:
            self._finish(job)
            return
        if job.item.media_type == options.AUDIO and options.is_thumbnail_error(raw) and find_output(work, options.AUDIO):
            # 앨범 아트 넣기만 실패: 음성 파일은 이미 있으므로 썸네일 없이 저장
            self._finish(job)
            return
        if options.is_bot_check(raw):
            # 바로 다시 시도하면 더 의심받으므로 재시도하지 않고, 3분 동안 새 다운로드를 멈춘다
            self.cooldown_until = time.time() + BOT_COOLDOWN_S
            self.stateChanged.emit()
            self._fail(item_id, options.friendly_error(raw) + " (3분 뒤 대기 항목을 이어서 받아요)", raw)
            self._release(item_id)
            self.message.emit("YouTube 봇 확인을 받았어요. 3분 쉬었다가 이어서 받을게요")
            return
        job.attempt += 1
        if options.is_forbidden(raw) and job.attempt < MAX_ATTEMPTS and self.db.get(item_id):
            # 403은 일시적인 경우가 많아 잠시 후 다시 시도 (yt-dlp가 이어받기)
            delay = int(RETRY_DELAY_S * job.attempt * 1000)
            job.lines.clear()

            def again(i=item_id, j=job):
                if self.jobs.get(i) is j and j.stop_reason is None and self.db.get(i):
                    self._start(self.db.get(i), j)

            QTimer.singleShot(delay, again)
            return
        self._fail(item_id, options.friendly_error(raw), raw)
        self._release(item_id)

    def _finish(self, job: _Job) -> None:
        item_id = job.item.id
        work = paths.work_dir(item_id)
        out = find_output(work, job.item.media_type)
        if not out:
            self._fail(item_id, "받은 파일을 찾지 못했어요", "\n".join(job.lines))
            self._release(item_id)
            return
        try:
            target = unique_path(self._target_dir(job.item.media_type), out.name)
            shutil.move(str(out), str(target))
        except OSError as e:
            self._fail(item_id, "저장 폴더에 파일을 옮기지 못했어요", str(e))
            self._release(item_id)
            return
        title = job.item.title or target.stem
        self.db.update(item_id, status=db.COMPLETED, progress=100.0, output_path=str(target), title=title,
                       error=None, error_detail=None, finished_at=time.time())
        self.progress.pop(item_id, None)
        shutil.rmtree(work, ignore_errors=True)
        self._release(item_id)
        self.itemChanged.emit(item_id)
        self.completed.emit(item_id)

    def _fail(self, item_id: int, reason: str, detail: str | None) -> None:
        if not self.db.get(item_id):
            return
        self.db.update(item_id, status=db.FAILED, error=reason, error_detail=detail, finished_at=time.time())
        self.progress.pop(item_id, None)
        self.itemChanged.emit(item_id)

    # ---- 이벤트 ----

    def _on_thumbnail(self, item_id: int, path: str) -> None:
        if self.db.get(item_id):
            self.db.update(item_id, thumbnail_path=path)
            self.itemChanged.emit(item_id)
        else:
            net.delete_thumbnail(item_id)

    def _on_network_changed(self) -> None:
        if not self.policy.allowed():
            # Wi-Fi가 끊기면 진행 중인 것을 멈추고 대기열로 (받던 부분은 유지)
            for job in list(self.jobs.values()):
                if job.runner and job.stop_reason is None:
                    job.stop_reason = "pause"
                    job.runner.kill()
            if self.jobs:
                self.message.emit("Wi-Fi·유선 연결이 끊겨 다운로드를 멈췄어요. 연결되면 이어서 받아요")
        self.schedule()
