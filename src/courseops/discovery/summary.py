"""A plain-data summary of a course for ``course info``."""

from __future__ import annotations

from typing import Any

from .inventory import Course


def summarize(course: Course) -> dict[str, Any]:
    """Return course metadata, modules in order, durations and counts."""
    info = course.manifest.course
    modules = []
    total = 0
    for module_id in course.manifest.modules:
        module = course.module(module_id)
        manifest = module.manifest if module else None
        entry: dict[str, Any] = {
            "id": module_id,
            "folder": module.path if module else None,
            "title": None,
            "duration": None,
            "prerequisites": [],
            "objectives": [],
            "examples": 0,
            "exercises": 0,
            "solutions": 0,
        }
        if manifest is not None:
            total += manifest.duration
            entry.update(
                title=manifest.title,
                duration=manifest.duration,
                prerequisites=list(manifest.prerequisites),
                objectives=list(manifest.objectives),
                examples=len(manifest.examples),
                exercises=len(manifest.exercises),
                solutions=sum(len(e.solutions) for e in manifest.exercises),
            )
        modules.append(entry)

    presentations = course.manifest.presentations
    return {
        "course": {
            "id": info.id,
            "name": info.name,
            "description": info.description,
            "language": info.language,
            "release": info.release,
        },
        "python": {
            "requires": course.manifest.python.requires,
            "command": list(course.manifest.python.command),
        },
        "modules": modules,
        "total_minutes": total,
        "student_repo": course.manifest.distribution.student_repo,
        "presentations": None
        if presentations is None
        else {
            "engine": presentations.engine,
            "directory": presentations.directory,
            "decks": [
                {"id": d.id, "file": d.file, "modules": list(d.modules)}
                for d in presentations.decks
            ],
        },
    }
