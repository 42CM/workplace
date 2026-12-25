"""Figures of a project (from 2.2.0). One function for each figure, so that overview, board, reports and export cannot differ.
Pure functions: records go in, numbers come out. Nothing here is stored."""
import datetime as dt

FINISHED = ("done", "approved")


def counted(packages):
    """The packages progress is measured by: without optional ones and without categories that only collect hours."""
    return [a for a in packages if not a["optional"] and a.get("kind", "package") == "package"]


def _weight(packages):
    """Planned days as weight. Packages without days count as one average package, so that the share does not jump when days are still missing."""
    given = [a["planned_days"] for a in packages if a["planned_days"]]
    avg = sum(given) / len(given) if given else 1
    return lambda a: a["planned_days"] or avg


def done_share(packages):
    """Finished part of the planned effort in per cent."""
    main = counted(packages)
    w = _weight(main)
    return round(100 * sum(w(a) for a in main if a["status"] in FINISHED) / sum(w(a) for a in main)) if main else 0


def planned_share(packages, today):
    """What part should be finished today according to the dates, in per cent. None as long as a package has no end."""
    main = counted(packages)
    if not main or any(not a["ends_on"] for a in main):
        return None
    w, now = _weight(main), dt.date.fromisoformat(today)

    def part(a):
        end = dt.date.fromisoformat(a["ends_on"])
        start = dt.date.fromisoformat(a["starts_on"]) if a["starts_on"] else end
        return 1 if now > end else 0 if now < start else ((now - start).days + 1) / ((end - start).days + 1)
    return round(100 * sum(w(a) * part(a) for a in main) / sum(w(a) for a in main))
