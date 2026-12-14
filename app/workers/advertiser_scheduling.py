"""Bounded manual producers and serialized catalog writes in one sync worker."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from collections.abc import AsyncIterator


class CycleSuperseded(RuntimeError):
    """A manual refresh invalidated the uncommitted background snapshot."""


@dataclass(frozen=True)
class AdvertiserCycle:
    coordinator: AdvertiserCoordinator
    profiles: tuple[str, ...]
    generations: tuple[int, ...]

    async def checkpoint(self) -> None:
        current = tuple(self.coordinator.generations[profile] for profile in self.profiles)
        if current != self.generations:
            raise CycleSuperseded("Background advertiser snapshot superseded")

    @asynccontextmanager
    async def database_section(self) -> AsyncIterator[None]:
        async with self.coordinator.write_lock:
            await self.checkpoint()
            yield


class AdvertiserCoordinator:
    def __init__(self, profiles: tuple[str, ...]):
        self.profiles = profiles
        self.generations = dict.fromkeys(profiles, 0)
        self.active_manual: set[str] = set()
        self.write_lock = asyncio.Lock()
        self.changed = asyncio.Condition()

    def eligible_profiles(self) -> tuple[str, ...]:
        # Never reclaim this process's long-running manual request as "stale".
        return tuple(profile for profile in self.profiles if profile not in self.active_manual)

    async def reserve_manual(self, profiles: tuple[str, ...]) -> tuple[str, ...]:
        async with self.changed:
            fresh = tuple(dict.fromkeys(profile for profile in profiles if profile not in self.active_manual))
            if not set(fresh).issubset(self.profiles):
                raise ValueError("Unknown manual advertiser profile")
            for profile in fresh:
                self.generations[profile] += 1
                self.active_manual.add(profile)
            self.changed.notify_all()
            return fresh

    async def release_manual(self, profile: str) -> None:
        async with self.changed:
            self.active_manual.remove(profile)
            self.changed.notify_all()

    async def begin_cycle(self, profiles: tuple[str, ...], *, manual: bool) -> AdvertiserCycle:
        async with self.changed:
            if not manual:
                await self.changed.wait_for(lambda: self.active_manual.isdisjoint(profiles))
            return AdvertiserCycle(self, profiles, tuple(self.generations[profile] for profile in profiles))


@asynccontextmanager
async def database_section(cycle: AdvertiserCycle | None) -> AsyncIterator[None]:
    if cycle is None:
        yield
    else:
        async with cycle.database_section():
            yield
