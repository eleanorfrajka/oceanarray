"""The people and sources behind a product: investigators, contributors, DOIs, licenses.

OceanSITES 1.4 people lists (PIs comma-, contributors semicolon-separated, parallel
attributes aligned by position); another file's lists are read leniently, oceanarray's
own strictly (:func:`read_own`); ``source_*`` keep the file's values first.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping, Sequence

import xarray as xr

from oceanarray.exceptions import MooringError
from oceanarray.history import append_history
from oceanarray.mooring.blocks import (
    CITATION_FIELDS,
    CONTRIBUTOR_ATTRS,
    CONTRIBUTOR_FIELDS,
    PI_ATTRS,
    PI_FIELDS,
    bare_doi,
    split_list,
)

log = logging.getLogger(__name__)

#: The separator each list is written with (OceanSITES 1.4).
PI_SEPARATOR = ", "
CONTRIBUTOR_SEPARATOR = "; "

#: The first oceanarray whose stage 1 cleans people (a stage file's
#: ``stage1_oceanarray_version``); files from before carry no such attribute.
CLEANED_SINCE = "0.6.0.post1.dev0"

#: The contributor role of a source file's creator, and of its publisher (NERC
#: G04 / ISO 19115).
CREATOR_ROLE = "originator"
PUBLISHER_ROLE = "publisher"

#: Titles stripped from a name, before or after it (case and a trailing dot
#: aside). Extend as new ones turn up in originators' files.
TITLES = frozenset(
    {"dr", "prof", "professor", "phd", "ph.d", "dphil", "mr", "mrs", "ms", "msc"}
)

_INITIALS = re.compile(r"^(?:[A-Z]\.\s?)+$")

#: A contributor role that makes the person a principal investigator too (some
#: originators name their PIs only this way).
_PI_ROLE = re.compile(r"principal investigator|\bPI\b", re.IGNORECASE)


def _is_title(word: str) -> bool:
    """Return whether *word* is a title (``Dr.``, ``Professor``, ``PhD``...)."""
    return word.strip().rstrip(".").casefold() in TITLES


def strip_titles(name: str) -> str:
    """Return *name* without titles (``"Dr. Fiamma Straneo"`` → ``"Fiamma Straneo"``), a space after each initial.

    Parameters
    ----------
    name : str
        A person's name as an originator wrote it.

    Returns
    -------
    str
    """
    # "M.Femke de Jong" reads as "M. Femke de Jong".
    words = re.sub(r"\.(?=[A-Z][a-z])", ". ", name).split()
    while words and _is_title(words[0]):
        words.pop(0)
    while words and _is_title(words[-1]):
        words.pop()
    return " ".join(words)


def split_names(value: object, n_paired: int | None = None) -> list[str]:
    """Split a names attribute into ``"Given Surname"`` names, titles removed.

    A ``;`` list reads a comma in a part as ``"Surname, Given"``; a comma-only list is read as
    pairs only when the paired list has half as many entries and every second part is a given name.

    Parameters
    ----------
    value : object
        The names attribute (``principal_investigator``, ``contributor_name``, ...).
    n_paired : int, optional
        Entries in the paired emails or ids.

    Returns
    -------
    list of str
    """
    text = "" if value is None else str(value)
    if ";" in text:
        out = []
        for part in split_list(text):
            pieces = [strip_titles(p) for p in part.split(",")]
            pieces = [p for p in pieces if p]
            if len(pieces) == 2:
                out.append(f"{pieces[1]} {pieces[0]}")
            elif pieces:
                out.append(" ".join(pieces))
        return out
    parts = [strip_titles(p) for p in split_list(text)]
    parts = [p for p in parts if p]
    if (
        n_paired
        and len(parts) > 1
        and n_paired * 2 == len(parts)
        and all(len(p.split()) == 1 or _INITIALS.match(p) for p in parts[1::2])
    ):
        return [f"{parts[i + 1]} {parts[i]}" for i in range(0, len(parts), 2)]
    return parts


def _aligned(n: int, values: list[str], label: str) -> list[str]:
    """Return *values* one per name, or empty entries (with a warning) when the counts differ, so nobody gets another's email."""
    if not values:
        return [""] * n
    if len(values) == n:
        return values
    log.warning(
        "%s: %d entries for %d names; left out (not paired).", label, len(values), n
    )
    return [""] * n


def _aligned_roles(n: int, values: list[str], label: str) -> list[str]:
    """Return one role per name: a single role goes to the first name only; other mismatched counts are left out."""
    if len(values) == 1 and n > 1:
        log.warning(
            "%s: 1 role for %d names; given to the first name, the others left blank.",
            label,
            n,
        )
        return values + [""] * (n - 1)
    return _aligned(n, values, label)


def _paired_count(*fields: object) -> int | None:
    """Return the number of entries the paired fields agree on, or None."""
    counts = {len(split_list(f)) for f in fields if split_list(f)}
    return counts.pop() if len(counts) == 1 else None


def _single(get: object, stem: str, role: str, prefix: str) -> list[dict[str, str]]:
    """Return the contributor entries of a ``<stem>_name`` / ``<stem>_email`` pair."""
    email = get(f"{stem}_email")  # type: ignore[operator]
    names = split_names(get(f"{stem}_name"), _paired_count(email))  # type: ignore[operator]
    emails = _aligned(len(names), split_list(email), f"{prefix}{stem}_email")
    return [
        {"name": n, "role": role, "email": e}
        for n, e in zip(names, emails, strict=True)
    ]


def people_from_attrs(
    attrs: Mapping[str, object],
    *,
    prefix: str = "",
    creator_role: str = CREATOR_ROLE,
) -> dict[str, list[dict[str, str]]]:
    """Return the principal investigators and contributor entries a file's attributes name.

    Each field splits on its own separator, so ``"A; B"`` names pair with ``"role 1, role 2"``
    roles. A field without one entry per name is left out, with a warning; the creator and
    publisher join the contributors; a file without PIs takes contributors whose role says PI.

    Parameters
    ----------
    attrs : Mapping
        A file's global attributes.
    prefix : str, optional
        ``"originator_"`` for an imported file's own attributes, ``""`` for a product.
    creator_role : str, optional
        The contributor role given to the file's creator (``creator_*``, or the non-standard
        ``file_creator_*``).

    Returns
    -------
    dict
        ``{"principal_investigator": [...], "contributor": [...]}`` (fields of :data:`PI_FIELDS`, :data:`CONTRIBUTOR_FIELDS`).
    """

    def get(name: str) -> object:
        return attrs.get(prefix + name)

    pi_values = {f: get(PI_ATTRS[f]) for f in PI_FIELDS[1:]}
    names = split_names(
        get("principal_investigator"), _paired_count(*pi_values.values())
    )
    columns = {
        f: _aligned(len(names), split_list(v), prefix + PI_ATTRS[f])
        for f, v in pi_values.items()
    }
    pis = [
        {"name": n, **{f: columns[f][i] for f in PI_FIELDS[1:]}}
        for i, n in enumerate(names)
    ]

    contributors = []
    for stem in ("creator", "file_creator"):
        contributors += _single(get, stem, creator_role, prefix)
    contributors += _single(get, "publisher", PUBLISHER_ROLE, prefix)
    role, email = get("contributor_role"), get("contributor_email")
    names = split_names(get("contributor_name"), _paired_count(email))
    roles = _aligned_roles(len(names), split_list(role), f"{prefix}contributor_role")
    emails = _aligned(len(names), split_list(email), f"{prefix}contributor_email")
    named = [
        {"name": n, "role": one, "email": e}
        for n, r, e in zip(names, roles, emails, strict=True)
        for one in split_roles(r)
    ]
    contributors += named
    if not pis:
        # Some originators name their PIs only by a contributor role.
        pis = [
            {"name": c["name"], "email": c["email"], "url": "", "id": ""}
            for c in named
            if _PI_ROLE.search(c["role"])
        ]
    return {"principal_investigator": pis, "contributor": contributors}


def split_roles(role: str) -> list[str]:
    """Return the roles one contributor entry names (``"data processing and interpretation"`` is two; a PI role reads ``"PI"``).

    Parameters
    ----------
    role : str
        One contributor's role, as the originator wrote it.

    Returns
    -------
    list of str
    """
    parts = [p.strip() for p in re.split(r"\s+and\s+|\s*&\s*", role or "")]
    out: list[str] = []
    for part in parts:
        one = "PI" if _PI_ROLE.search(part) else part
        if one.casefold() not in (o.casefold() for o in out):
            out.append(one)
    return [o for o in out if o] or [""]


def _name_key(person: Mapping[str, str]) -> str:
    """Return a person's name without titles, initials, case, dots or spaces, for matching."""
    words = strip_titles(person.get("name", "").replace(".", ". ")).split()
    words = [w for w in words if len(w.rstrip(".")) > 1]
    return "".join(w.rstrip(".,").casefold() for w in words)


def _same(a: Mapping[str, str], b: Mapping[str, str]) -> bool:
    """Return whether two entries are one person: different ids tell apart; else one id, email or name makes them one."""
    ia, ib = a.get("id", "").strip().lower(), b.get("id", "").strip().lower()
    if ia and ib:
        return ia == ib
    ea, eb = a.get("email", "").strip().lower(), b.get("email", "").strip().lower()
    if ea and ea == eb:
        return True
    return bool(_name_key(a)) and _name_key(a) == _name_key(b)


def merge_people(  # noqa: C901
    groups: Iterable[Mapping[str, list[dict[str, str]]]],
) -> dict[str, list[dict[str, str]]]:
    """Join several people lists without repeats, in order of first appearance.

    A PI appears once, a contributor once per role; the first name, url and id are kept and the
    newest email, the earlier one named in a warning.

    Parameters
    ----------
    groups : iterable of dict
        Outputs of :func:`people_from_attrs` or of this function.

    Returns
    -------
    dict
    """
    out: dict[str, list[dict[str, str]]] = {
        "principal_investigator": [],
        "contributor": [],
    }
    replaced: dict[str, set[str]] = {}
    for group in groups:
        for kind, fields in (
            ("principal_investigator", PI_FIELDS),
            ("contributor", CONTRIBUTOR_FIELDS),
        ):
            for person in group.get(kind, []):
                entry = {f: str(person.get(f, "") or "").strip() for f in fields}
                if not entry["name"]:
                    continue
                same = [p for p in out[kind] if _same(p, entry)]
                for p in same:
                    for f in fields:
                        if f == "role" or not entry[f]:
                            continue
                        if f == "email" and p[f] and entry[f].lower() != p[f].lower():
                            # The newest email is kept (people move); the old one
                            # is named in a warning.
                            replaced.setdefault(p["name"], set()).add(p[f])
                            p[f] = entry[f]
                        elif not p[f]:
                            p[f] = entry[f]
                if kind == "contributor" and same:
                    role = entry["role"].casefold()
                    if not role or any(p["role"].casefold() == role for p in same):
                        # A repeat, or a blank role for someone already listed.
                        continue
                    blank = next((p for p in same if not p["role"]), None)
                    if blank is not None:
                        # A blank-role entry of this person takes the role.
                        blank["role"] = entry["role"]
                        continue
                    # The same person in a new role: an entry of its own, with the
                    # name and email of their first entry.
                    entry = {
                        **entry,
                        "name": same[0]["name"],
                        "email": same[0]["email"],
                    }
                elif same:
                    continue
                out[kind].append(entry)
    # A PI listed without an email takes the one their contributor entry has.
    for pi in out["principal_investigator"]:
        if not pi["email"]:
            pi["email"] = next(
                (c["email"] for c in out["contributor"] if c["email"] and _same(c, pi)),
                "",
            )
    for name, emails in replaced.items():
        log.warning(
            "%s: earlier email(s) %s replaced by the newest.", name, sorted(emails)
        )
    return out


def _clean(value: str, separator: str, label: str) -> str:
    """Return *value* cut at the first *separator* (with a warning), so it cannot shift the later entries."""
    mark = separator.strip()
    if mark in value:
        log.warning(
            "%s: %r holds the list separator %r; kept up to it.", label, value, mark
        )
        return value.split(mark)[0].strip()
    return value


def to_attrs(people: Mapping[str, list[dict[str, str]]]) -> dict[str, str]:
    """Return the OceanSITES attributes for a people list, one entry per person and role in every parallel attribute.

    Parameters
    ----------
    people : dict
        As :func:`people_from_attrs` or :func:`merge_people` return.

    Returns
    -------
    dict of str to str
    """
    out: dict[str, str] = {}
    for kind, names, sep in (
        ("principal_investigator", PI_ATTRS, PI_SEPARATOR),
        ("contributor", CONTRIBUTOR_ATTRS, CONTRIBUTOR_SEPARATOR),
    ):
        entries = people.get(kind, [])
        for field, attr in names.items():
            values = [_clean(e.get(field, ""), sep, attr) for e in entries]
            # Contributor fields are written whenever there is a contributor, so
            # their entry counts always show; a PI field nobody has is left out.
            if any(values) or (kind == "contributor" and entries):
                out[attr] = sep.join(values)
    return out


def clean(attrs: Mapping[str, object]) -> dict[str, str]:
    """Return the people attributes stage 1 writes: the file's ``originator_*`` lists, read leniently and joined.

    Parameters
    ----------
    attrs : Mapping
        The file's global attributes as read.

    Returns
    -------
    dict of str to str
    """
    return to_attrs(merge_people([people_from_attrs(attrs, prefix="originator_")]))


def read_own(attrs: Mapping[str, object]) -> dict[str, list[dict[str, str]]]:
    """Read the people lists oceanarray wrote, strictly: no titles, pairs or roles interpreted.

    Parameters
    ----------
    attrs : Mapping
        A stage, stack or Stack cat file's global attributes.

    Returns
    -------
    dict

    Raises
    ------
    oceanarray.exceptions.MooringError
        A list whose parallel attributes have different entry counts.
    """
    out: dict[str, list[dict[str, str]]] = {}
    for kind, names, sep in (
        ("principal_investigator", PI_ATTRS, PI_SEPARATOR),
        ("contributor", CONTRIBUTOR_ATTRS, CONTRIBUTOR_SEPARATOR),
    ):
        columns = {
            field: str(attrs[attr]).split(sep)
            if attrs.get(attr) not in (None, "")
            else None
            for field, attr in names.items()
        }
        n = len(columns["name"]) if columns["name"] is not None else 0
        for field, values in columns.items():
            if values is not None and len(values) != n:
                where = (
                    f"{attrs['mooring_name']}: " if attrs.get("mooring_name") else ""
                )
                raise MooringError(
                    f"{where}{names[field]} has {len(values)} entries for {n} "
                    "names; the people lists of an oceanarray file must line up "
                    "(rerun from stage 1)."
                )
        out[kind] = [
            {
                field: (values[i].strip() if values is not None else "")
                for field, values in columns.items()
            }
            for i in range(n)
        ]
    return out


def cleaned_at_stage1(attrs: Mapping[str, object]) -> bool:
    """Return whether a stage file's people were cleaned by its stage 1 (version at least :data:`CLEANED_SINCE`).

    Parameters
    ----------
    attrs : Mapping
        A stage file's global attributes.

    Returns
    -------
    bool
    """
    from oceanarray import provenance

    return provenance.requires_version(
        attrs, CLEANED_SINCE, key=provenance.stage_version_attr(1)
    )


# ── People and source from the mooring YAML ─────────────────────────

#: The ``source_*`` attributes a product carries: one per citation field, and the note.
SOURCE_ATTRS: tuple[str, ...] = (
    *(f"source_{f}" for f in CITATION_FIELDS),
    "source_note",
)


def people_from_block(block: Mapping[str, object]) -> dict[str, str]:
    """Return the people attributes a mooring YAML's ``people:`` block gives, read as a file's own lists are.

    Parameters
    ----------
    block : Mapping
        The ``people:`` block (OceanSITES 1.4 field names).

    Returns
    -------
    dict of str to str
    """
    return to_attrs(merge_people([people_from_attrs(block)]))


def source_attrs(
    attrs: Mapping[str, object], block: Mapping[str, object] | None
) -> tuple[dict[str, str], list[str]]:
    """Return the ``source_*`` attributes for a file: its own values first, the ``source:`` block filling the rest.

    Parameters
    ----------
    attrs : Mapping
        The file's global attributes.
    block : Mapping or None
        The mooring YAML's ``source:`` block.

    Returns
    -------
    tuple of (dict of str to str, list of str)
        The attributes, and the fields both gave.
    """
    block = block or {}
    out: dict[str, str] = {}
    both: list[str] = []
    for field in CITATION_FIELDS:
        own = str(attrs.get(f"originator_{field}") or "").strip()
        given = str(block.get(field) or "").strip()
        if own and given and own != given:
            both.append(
                f"source {field}: the file's value is kept; the mooring YAML's "
                f"{given!r} is not used"
            )
        value = own or given
        if field == "doi" and value:
            value = bare_doi(value) or value
        if value:
            out[f"source_{field}"] = value
    note = str(block.get("source_note") or "").strip()
    if note:
        out["source_note"] = note
    return out, both


def _is_link(text: str) -> bool:
    """Return whether *text* is a URL or a DOI (not a piece of a bibliographic reference)."""
    return bool(re.match(r"(https?://|doi:|10\.\d{4,}/)\S+$", text))


def list_items(value: object) -> list[str]:
    """Split a list attribute on ``;`` (and on commas between URLs or DOIs) into distinct items, in order.

    Parameters
    ----------
    value : object
        The attribute's value, or None.

    Returns
    -------
    list of str
    """
    items: list[str] = []
    for part in str(value or "").split(";"):
        pieces = [p.strip() for p in part.split(",")]
        for item in pieces if all(_is_link(p) for p in pieces) else [part.strip()]:
            if item and item not in items:
                items.append(item)
    return items


def _names_doi(text: str, doi: str) -> bool:
    """Return whether *text* names *doi* itself, not a longer DOI that starts with it."""
    # Before it: anything but a DOI character (a doi.org URL's "/" is fine);
    # after it: not a longer DOI.
    return bool(re.search(rf"(?<![\w.-]){re.escape(doi)}(?![\w/-])", text))


def _derived(sources: Sequence[Mapping[str, object]]) -> tuple[list[str], list[str]]:
    """Return each distinct source's citation (with its DOI) and the references."""
    derived: list[str] = []
    refs: list[str] = []
    for src in sources:
        # A source may name several DOIs, joined by "; " (a DOI holds no "; ").
        dois = [
            d
            for d in (bare_doi(p) for p in str(src.get("source_doi") or "").split("; "))
            if d
        ]
        # The source's own citation, verbatim, with its DOI when the text lacks it.
        citation = str(src.get("source_citation") or "").strip()
        missing = [f"doi:{d}" for d in dois if not _names_doi(citation, d)]
        cited = [" ".join([citation, *missing])] if citation else missing
        for c in cited:
            if c and c not in derived:
                derived.append(c)
        for ref in [f"doi:{d}" for d in dois] + list_items(
            src.get("source_references")
        ):
            if ref not in refs:
                refs.append(ref)
    return derived, refs


def product_citation(sources: Sequence[Mapping[str, object]]) -> dict[str, str]:
    """Return how to cite a product built from *sources*: their citations, licenses and references, joined.

    Parameters
    ----------
    sources : sequence of Mapping
        The ``source_*`` attributes of each input.

    Returns
    -------
    dict of str to str
    """
    derived, refs = _derived(sources)
    licenses: list[str] = []
    for src in sources:
        text = str(src.get("source_license") or "").strip()
        if text and text not in licenses:
            licenses.append(text)
    out = {}
    if derived:
        out["citation"] = "; ".join(derived)
    if licenses:
        out["license"] = "; ".join(licenses)
    if refs:
        out["references"] = "; ".join(refs)
    return out


def apply_product_citation(
    ds: xr.Dataset, title: str, sources: Sequence[Mapping[str, object]]
) -> xr.Dataset:
    """Set a product's ``citation``, ``license`` and ``references`` from its sources, and add the :func:`derivation` line to history.

    Parameters
    ----------
    ds : xarray.Dataset
        The product.
    title : str
        What the product is, e.g. ``"CF5_2020 stack"``.
    sources : sequence of Mapping
        The ``source_*`` attributes of each input.

    Returns
    -------
    xarray.Dataset
    """
    from oceanarray import provenance

    for key in ("citation", "license", "references"):
        ds.attrs.pop(key, None)
    ds.attrs.update(product_citation(sources))
    version = provenance.version_attrs()[provenance.VERSION_ATTR]
    append_history(ds, derivation(title, version, sources))
    return ds


def derivation(
    title: str, version: str, sources: Sequence[Mapping[str, object]]
) -> str:
    """Return the history line saying what a product was built with and from.

    Parameters
    ----------
    title : str
        What the product is, e.g. ``"CF5_2020 stack"``.
    version : str
        The oceanarray version that built it.
    sources : sequence of Mapping
        The ``source_*`` attributes of each input.

    Returns
    -------
    str
    """
    from oceanarray import provenance

    public = provenance.public_version(version) or str(version)
    derived, _ = _derived(sources)
    line = f"{title} built with oceanarray {public}"
    # One history entry: "; " separates entries, so the citations are kept apart
    # with " | " and any "; " inside one becomes ", ".
    cited = " | ".join(c.rstrip(".").replace("; ", ", ") for c in derived)
    return f"{line} from: {cited}" if derived else line


def deployment_sources(
    attrs: Mapping[str, object], record: Mapping[str, Sequence] | None = None
) -> list[dict[str, str]]:
    """Return the ``source_*`` of each input a product was built from.

    Parameters
    ----------
    attrs : Mapping
        The product's global attributes.
    record : Mapping of str to sequence, optional
        A site product's ``deployment_source_<field>`` values, one per deployment.

    Returns
    -------
    list of dict of str to str
    """
    keys = [f"source_{f}" for f in CITATION_FIELDS]
    if record:
        n = max((len(v) for v in record.values()), default=0)
        return [
            {
                key: str(record[f"deployment_{key}"][i])
                for key in keys
                if f"deployment_{key}" in record and str(record[f"deployment_{key}"][i])
            }
            for i in range(n)
        ]
    own = {key: str(attrs[key]) for key in keys if attrs.get(key)}
    return [own] if own else []


def join_values(
    attrs_seq: Sequence[Mapping[str, object]],
    keys: Sequence[str],
    *,
    what: str,
    warn: Sequence[str] = (),
    lists: Sequence[str] = (),
) -> dict[str, str]:
    """Return attributes of several files, each value kept once, in order, differing ones joined with ``"; "``.

    Parameters
    ----------
    attrs_seq : Sequence of Mapping
        The global attributes of each file, in order.
    keys : Sequence of str
        The attributes to join.
    what : str
        What the files are, for the warning.
    warn : Sequence of str, optional
        Attributes for which a second value warns.
    lists : Sequence of str, optional
        Attributes joined item by item (:func:`list_items`).

    Returns
    -------
    dict of str to str
    """
    out: dict[str, str] = {}
    for key in keys:
        values: list[str] = []
        for attrs in attrs_seq:
            value = str(attrs.get(key) or "").strip()
            if value and value not in values:
                values.append(value)
        if key in lists:
            # Warn only when the files list different items, not the same ones
            # in another order.
            differ = len({frozenset(list_items(v)) for v in values}) > 1
            values = list_items("; ".join(values))
        else:
            differ = len(values) > 1
        if differ and key in warn:
            log.warning(
                f"  {what} give {len(values)} values of {key}; all are kept"
                + (", and a user must follow each" if key == "source_license" else "")
            )
        if values:
            out[key] = "; ".join(values)
    return out


def join_sources(
    attrs_seq: Sequence[Mapping[str, object]],
    *,
    what: str,
    warn: Sequence[str] = SOURCE_ATTRS,
) -> dict[str, str]:
    """Return the ``source_*`` attributes of several files, one joined value each.

    Parameters
    ----------
    attrs_seq : Sequence of Mapping
        The global attributes of each file, in order.
    what : str
        What the files are, for the warning.
    warn : Sequence of str, optional
        Attributes for which a second value warns.

    Returns
    -------
    dict of str to str
    """
    return join_values(
        attrs_seq, SOURCE_ATTRS, what=what, warn=warn, lists=("source_references",)
    )
