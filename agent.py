"""Rollenbasiertes Designmuster – Agenten und Dispatcher.

Architektur:
- Jeder Agent hat eine feste Rolle (z.B. 'security', 'developer', 'worker').
- Ein Dispatcher verteilt Aufgaben basierend auf dem required_role-Feld.
- Agenten ohne spezifische Rolleanforderung werden an den am wenigsten
  ausgelasteten Agenten vergeben (Round-Robin mit Load-Balancing).
- Kein hierarchischer Baum – flache Rollengruppen.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from typing import Dict, List, Optional

from concurrent.futures import Future, ThreadPoolExecutor

from models import (
    AgentMetrics,
    DependencyStatus,
    SystemMetrics,
    Task,
    TaskStatus,
)

logger = logging.getLogger(__name__)

_POLL_INTERVAL = 0.05


# ============================================================
# Rollenbasierter Agent
# ============================================================

class RoleBasedAgent:
    """Ein Agent mit einer festen Rolle."""

    def __init__(
        self,
        agent_id: str,
        role: str = "worker",
        capacity: float = 1.0,
        failure_rate: float = 0.0,
        processing_speed: float = 1.0,
    ) -> None:
        self.agent_id = agent_id
        self.role = role
        self.capacity = capacity
        self.current_load: float = 0.0
        self.failure_rate = failure_rate
        self.processing_speed = processing_speed
        self.metrics = AgentMetrics()
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return (
            f"RoleBasedAgent({self.agent_id!r}, role={self.role!r}, "
            f"load={self.current_load:.2f}/{self.capacity:.2f})"
        )

    def can_accept_task(self, task: Task) -> bool:
        with self._lock:
            return (self.current_load + task.capacity_cost) <= self.capacity

    def matches_role(self, task: Task) -> bool:
        """Prueft ob die Rolle des Agenten zur Aufgabe passt."""
        if task.required_role is None:
            return True
        return self.role == task.required_role

    def execute_task(self, task: Task) -> Task:
        """Fuehrt die Aufgabe aus."""
        with self._lock:
            self.current_load += task.capacity_cost

        task.status = TaskStatus.IN_PROGRESS
        task.assigned_to = self.agent_id
        self.metrics.messages_received += 1

        try:
            proc_time = task.complexity / self.processing_speed
            proc_time *= random.uniform(0.8, 1.2)
            time.sleep(proc_time)

            if random.random() < self.failure_rate:
                raise RuntimeError(
                    f"Agent {self.agent_id} failed on task {task.task_id}"
                )

            task.status = TaskStatus.COMPLETED
            task.result = f"Result from {self.agent_id} (role={self.role}) for {task.name}"
            task.completed_at = time.time()
            self.metrics.tasks_completed += 1
            self.metrics.total_processing_time += proc_time

        except Exception as exc:
            task.status = TaskStatus.FAILED
            task.result = str(exc)
            task.completed_at = time.time()
            self.metrics.tasks_failed += 1
            logger.warning("Task %s failed: %s", task.task_id, exc)

        finally:
            with self._lock:
                self.current_load -= task.capacity_cost
            self.metrics.messages_sent += 1

        return task


# ============================================================
# Rollen-Dispatcher (zentrale Verteilung nach Rollen)
# ============================================================

class RoleBasedDispatcher:
    """Verteilt Aufgaben an Agenten basierend auf deren Rolle.

    - Tasks mit required_role -> nur an Agenten dieser Rolle.
    - Tasks ohne required_role -> an den am wenigsten ausgelasteten Agenten.
    """

    def __init__(
        self,
        agents: List[RoleBasedAgent],
        max_workers: int = 8,
    ) -> None:
        self.agents = agents
        self._role_groups: Dict[str, List[RoleBasedAgent]] = {}
        for agent in agents:
            self._role_groups.setdefault(agent.role, []).append(agent)

        self.completed_tasks: Dict[str, Task] = {}
        self.system_metrics = SystemMetrics()
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._lock = threading.Lock()

    def _check_dependencies(self, task: Task) -> DependencyStatus:
        for dep_id in task.dependencies:
            if dep_id not in self.completed_tasks:
                return DependencyStatus.WAITING
            if self.completed_tasks[dep_id].status == TaskStatus.FAILED:
                return DependencyStatus.FAILED
        return DependencyStatus.MET

    def _find_best_agent(self, task: Task) -> Optional[RoleBasedAgent]:
        """Waehlt den besten Agenten basierend auf Rolle und Auslastung."""
        if task.required_role:
            candidates = self._role_groups.get(task.required_role, [])
        else:
            candidates = self.agents

        candidates = [a for a in candidates if a.can_accept_task(task)]
        if not candidates:
            return None

        return min(
            candidates,
            key=lambda a: a.current_load / a.capacity if a.capacity > 0 else float("inf"),
        )

    def _dispatch_task(self, task: Task) -> Task:
        """Verteilt eine Aufgabe an den passenden Agenten."""

        # 1. Abhaengigkeiten abwarten
        wait_start = time.time()
        while True:
            dep = self._check_dependencies(task)
            if dep is DependencyStatus.MET:
                break
            if dep is DependencyStatus.FAILED:
                task.status = TaskStatus.FAILED
                task.result = f"Dependency failed for {task.name}"
                task.completed_at = time.time()
                with self._lock:
                    self.completed_tasks[task.task_id] = task
                    self.system_metrics.tasks_failed += 1
                logger.warning("Task '%s' skipped: dependency failed", task.name)
                return task
            time.sleep(_POLL_INTERVAL)
            with self._lock:
                self.system_metrics.bottleneck_events += 1
        wait_time = time.time() - wait_start

        # 2. Besten Agenten finden (mit Retry)
        agent: Optional[RoleBasedAgent] = None
        find_start = time.time()
        while agent is None:
            agent = self._find_best_agent(task)
            if agent is None:
                time.sleep(_POLL_INTERVAL)
                with self._lock:
                    self.system_metrics.bottleneck_events += 1
        dispatch_time = time.time() - find_start

        with self._lock:
            self.system_metrics.delegation_overhead += wait_time + dispatch_time

        logger.info(
            "Dispatcher -> '%s' (role=%s) fuer '%s' (wait=%.3fs, find=%.3fs)",
            agent.agent_id,
            agent.role,
            task.name,
            wait_time,
            dispatch_time,
        )

        # 3. Agent fuehrt aus
        result_task = agent.execute_task(task)

        with self._lock:
            self.completed_tasks[task.task_id] = result_task
            if result_task.status == TaskStatus.COMPLETED:
                self.system_metrics.tasks_completed += 1
            else:
                self.system_metrics.tasks_failed += 1

        return result_task

    def execute(self, tasks: List[Task]) -> SystemMetrics:
        """Fuehrt alle Aufgaben rollenbasiert aus."""
        self.system_metrics = SystemMetrics(
            total_tasks=len(tasks),
            start_time=time.time(),
        )
        self.completed_tasks = {}

        logger.info(
            "\n%s\nROLLENBASIERTES MUSTER – Starte %d Aufgaben\n%s",
            "=" * 60,
            len(tasks),
            "=" * 60,
        )

        futures: Dict[str, Future] = {}
        for task in tasks:
            futures[task.task_id] = self._executor.submit(self._dispatch_task, task)

        for task_id, future in futures.items():
            try:
                result = future.result(timeout=120)
                logger.info(
                    "  Task '%s' done (%s)", result.name, result.status.value
                )
            except Exception as exc:
                logger.error("  Task %s exception: %s", task_id, exc)
                self.system_metrics.tasks_failed += 1

        self.system_metrics.end_time = time.time()
        self.system_metrics.total_latency = (
            self.system_metrics.end_time - self.system_metrics.start_time
        )
        self._collect_agent_metrics()
        return self.system_metrics

    def _collect_agent_metrics(self) -> None:
        total_msgs = sum(
            a.metrics.messages_sent + a.metrics.messages_received
            for a in self.agents
        )
        self.system_metrics.total_messages = total_msgs

        for agent in self.agents:
            busy_ratio = (
                agent.metrics.total_processing_time / self.system_metrics.total_latency
                if self.system_metrics.total_latency > 0
                else 0.0
            )
            self.system_metrics.agent_utilization[agent.agent_id] = min(
                busy_ratio, 1.0
            )

        self.system_metrics.max_concurrent_agents = len(self.agents)
