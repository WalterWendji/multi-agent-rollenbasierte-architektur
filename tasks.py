"""Aufgabenklassen-Factories und Agenten-Builder (rollenbasiert).

Dieselben Aufgaben wie beim hierarchischen Muster, aber die Topologie
ist flach und rollenbasiert – kein Baum, sondern Rollengruppen.
"""

from __future__ import annotations

import random
from typing import List

from models import Task
from agent import RoleBasedAgent, RoleBasedDispatcher


# ============================================================
# Aufgabenklasse A – Sequenzielles Projekt mit Abhaengigkeiten
# ============================================================

def create_task_class_a() -> List[Task]:
    return [
        Task(task_id="A1", name="Requirements Analysis", complexity=0.5, required_role="analyst"),
        Task(task_id="A2", name="System Design",         complexity=0.6, dependencies=["A1"], required_role="analyst"),
        Task(task_id="A3", name="Modul A Development",   complexity=0.8, dependencies=["A2"], required_role="developer"),
        Task(task_id="A4", name="Modul B Development",   complexity=0.7, dependencies=["A2"], required_role="developer"),
        Task(task_id="A5", name="Modul C Development",   complexity=0.9, dependencies=["A2"], required_role="developer"),
        Task(task_id="A6", name="Integration",           complexity=0.6, dependencies=["A3", "A4", "A5"], required_role="ops"),
        Task(task_id="A7", name="System Testing",        complexity=0.5, dependencies=["A6"], required_role="ops"),
        Task(task_id="A8", name="Deployment",            complexity=0.3, dependencies=["A7"], required_role="ops"),
    ]


# ============================================================
# Aufgabenklasse B – Rollenbasiertes Review (parallel, dann merge)
# ============================================================

def create_task_class_b() -> List[Task]:
    return [
        Task(task_id="B1", name="Security Review",         complexity=0.7, required_role="security"),
        Task(task_id="B2", name="Performance Review",      complexity=0.6, required_role="performance"),
        Task(task_id="B3", name="Usability Review",        complexity=0.5, required_role="usability"),
        Task(task_id="B4", name="Code Quality Review",     complexity=0.6, required_role="quality"),
        Task(task_id="B5", name="Architecture Compliance", complexity=0.7, required_role="architecture"),
        Task(task_id="B6", name="Scalability Assessment",  complexity=0.6, required_role="performance"),
        Task(task_id="B7", name="Review Consolidation",    complexity=0.4,
             dependencies=["B1", "B2", "B3", "B4", "B5", "B6"]),
        Task(task_id="B8", name="Final Recommendation",    complexity=0.3, dependencies=["B7"]),
    ]


# ============================================================
# Aufgabenklasse C – Ressourcenallokation mit Kapazitaetslimits
# ============================================================

def create_task_class_c() -> List[Task]:
    tasks = [
        Task(
            task_id=f"C{i}",
            name=f"Workload Unit {i}",
            complexity=random.uniform(0.3, 1.0),
            capacity_cost=random.uniform(0.2, 0.8),
        )
        for i in range(1, 11)
    ]
    tasks[3].dependencies = ["C1", "C2"]
    tasks[7].dependencies = ["C5", "C6"]
    return tasks


# ============================================================
# Agenten-Builder (Rollengruppen)
# ============================================================

_DEFAULT_FAILURE_RATE = 0.05


def _build_agents_a() -> List[RoleBasedAgent]:
    """Mehrere Rollen-Agenten fuer Klasse A (analyse, dev, ops)."""
    agents: List[RoleBasedAgent] = []
    # Analyse-Team
    for i in range(2):
        agents.append(RoleBasedAgent(
            f"analyst-{i}", role="analyst", capacity=2, processing_speed=1.0,
            failure_rate=_DEFAULT_FAILURE_RATE,
        ))
    # Dev-Team
    for i in range(3):
        agents.append(RoleBasedAgent(
            f"developer-{i}", role="developer", capacity=2, processing_speed=1.2,
            failure_rate=_DEFAULT_FAILURE_RATE,
        ))
    # Ops-Team
    for i in range(2):
        agents.append(RoleBasedAgent(
            f"ops-{i}", role="ops", capacity=2, processing_speed=1.0,
            failure_rate=_DEFAULT_FAILURE_RATE,
        ))
    return agents


def _build_agents_b() -> List[RoleBasedAgent]:
    """Je ein Experte pro Rolle fuer Klasse B."""
    agents: List[RoleBasedAgent] = []
    for role in ("security", "performance", "usability", "quality", "architecture"):
        agents.append(RoleBasedAgent(
            f"{role}-expert", role=role, capacity=2, processing_speed=1.0,
            failure_rate=_DEFAULT_FAILURE_RATE,
        ))
    # Generalist fuer Consolidation/Recommendation
    agents.append(RoleBasedAgent(
        "generalist", role="worker", capacity=2, processing_speed=1.0,
        failure_rate=_DEFAULT_FAILURE_RATE,
    ))
    return agents


def _build_agents_c() -> List[RoleBasedAgent]:
    """Worker-Pool fuer Klasse C."""
    return [
        RoleBasedAgent(
            f"worker-{i}", role="worker", capacity=1.0,
            processing_speed=random.uniform(0.8, 1.3),
            failure_rate=_DEFAULT_FAILURE_RATE,
        )
        for i in range(4)
    ]


_AGENT_BUILDERS = {
    "A": _build_agents_a,
    "B": _build_agents_b,
    "C": _build_agents_c,
}


def build_dispatcher(task_class: str) -> RoleBasedDispatcher:
    """Erzeugt den Dispatcher mit passenden Rollenagenten."""
    builder = _AGENT_BUILDERS.get(task_class)
    if builder is None:
        raise ValueError(f"Unbekannte Aufgabenklasse: {task_class!r}")
    agents = builder()
    return RoleBasedDispatcher(agents)
