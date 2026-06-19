"""
定时任务模块

支持：
- 每天/每周/每月 定时清理
- 开机自动清理
- 定时任务开关
"""

import threading
import time
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field
from typing import Callable, Optional


class ScheduleType(Enum):
    DAILY = '每天'
    WEEKLY = '每周'
    MONTHLY = '每月'
    ONCE = '单次'


@dataclass
class ScheduleConfig:
    """定时任务配置"""
    enabled: bool = False
    schedule_type: ScheduleType = ScheduleType.DAILY
    time_str: str = '02:00'        # 执行时间 (HH:MM)
    day_of_week: int = 0            # 0=周一, 6=周日 (WEEKLY)
    day_of_month: int = 1           # 1-28 (MONTHLY)
    auto_clean: bool = True         # 是否自动清理（还是仅扫描）


class Scheduler:
    """定时任务调度器"""

    def __init__(self):
        self.config = ScheduleConfig()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._on_trigger: Optional[Callable] = None
        self._last_run: Optional[datetime] = None

    def set_callback(self, callback):
        """设置触发回调"""
        self._on_trigger = callback

    @property
    def last_run(self):
        return self._last_run

    def start(self):
        """启动定时任务"""
        if not self.config.enabled:
            return

        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """停止定时任务"""
        self._running = False

    def _run_loop(self):
        """定时检查循环"""
        while self._running:
            if self._should_run():
                self._last_run = datetime.now()
                if self._on_trigger:
                    self._on_trigger(self.config.auto_clean)

            # 每分钟检查一次
            time.sleep(60)

    def _should_run(self):
        """判断是否应该执行"""
        now = datetime.now()
        hour, minute = map(int, self.config.time_str.split(':'))

        # 检查时间是否匹配（允许1分钟误差）
        if now.hour != hour or now.minute != minute:
            return False

        if self.config.schedule_type == ScheduleType.DAILY:
            return True

        elif self.config.schedule_type == ScheduleType.WEEKLY:
            # 周一=0, 周日=6
            return now.weekday() == self.config.day_of_week

        elif self.config.schedule_type == ScheduleType.MONTHLY:
            return now.day == self.config.day_of_month

        return False

    def get_next_run_time(self):
        """计算下次执行时间"""
        if not self.config.enabled:
            return None

        now = datetime.now()
        hour, minute = map(int, self.config.time_str.split(':'))

        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

        if target <= now:
            target += timedelta(days=1)

        if self.config.schedule_type == ScheduleType.WEEKLY:
            # 计算到目标星期几
            days_ahead = self.config.day_of_week - target.weekday()
            if days_ahead < 0:
                days_ahead += 7
            target += timedelta(days=days_ahead)

        elif self.config.schedule_type == ScheduleType.MONTHLY:
            # 简化：下个月的目标日期
            if target.day < self.config.day_of_month:
                target = target.replace(day=self.config.day_of_month)

        return target
