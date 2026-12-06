"""Static Universitas Indonesia organization code catalog and resolver."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re
from types import MappingProxyType

_ORG_DATA_PATH = Path(__file__).resolve().parent / 'data' / 'org_code_details.json'

_FACULTY_EN_MAP: dict[str, tuple[str, str]] = {
    'Kedokteran': ('Faculty of Medicine', 'FK'),
    'Kedokteran Gigi': ('Faculty of Dentistry', 'FKG'),
    'Matematika & Ilmu Pengetahuan Alam': ('Faculty of Mathematics and Natural Sciences', 'SCI'),
    'Teknik': ('Faculty of Engineering', 'ENG'),
    'Hukum': ('Faculty of Law', 'LAW'),
    'Ekonomi': ('Faculty of Economics and Business', 'FEB'),
    'Ekonomi & Bisnis': ('Faculty of Economics and Business', 'FEB'),
    'Ilmu Pengetahuan Budaya': ('Faculty of Humanities', 'HUM'),
    'Psikologi': ('Faculty of Psychology', 'FPSI'),
    'Ilmu Sosial & Ilmu Politik': ('Faculty of Social and Political Sciences', 'FISIP'),
    'Kesehatan Masyarakat': ('Faculty of Public Health', 'FKM'),
    'Ilmu Komputer': ('Faculty of Computer Science', 'CS'),
    'Ilmu Keperawatan': ('Faculty of Nursing', 'FIK'),
    'Farmasi': ('Faculty of Pharmacy', 'PHARM'),
    'Ilmu Administrasi': ('Faculty of Administrative Sciences', 'FIA'),
    'Program Pendidikan Vokasi': ('Vocational Education Program', 'VOKASI'),
    'Sekolah Ilmu Lingkungan': ('School of Environmental Science', 'SIL'),
    'Sekolah Kajian Stratejik & Global': ('School of Strategic and Global Studies', 'SKSG'),
}

_PROGRAM_TYPE_RE = re.compile(r'^(S1|S2|S3|D3|D4|Profesi|Spesialis)', re.IGNORECASE)
_MAJOR_SPLIT_RE = re.compile(r'^(.*?)(?:\s*\((.*?)\))?$')


@dataclass(frozen=True)
class OrgDetail:
    """Normalized faculty and study program metadata for a UI kd_org code."""

    fakultas: str
    faculty: str
    faculty_en: str
    fak: str
    fac: str
    prodi: str
    major: str
    study_program: str
    program_type: str
    educational_program: str


def _normalize_faculty_id(raw_faculty: str) -> tuple[str, str]:
    trimmed = raw_faculty.strip()
    base = re.sub(r'^Fakultas\s+', '', trimmed, flags=re.IGNORECASE)
    if trimmed.startswith(('Fakultas', 'Sekolah', 'Program')):
        full = trimmed
    else:
        full = f'Fakultas {base}'
    return base, full


def _extract_program_type(raw_program: str) -> str:
    stripped = raw_program.strip()
    match = _PROGRAM_TYPE_RE.match(stripped)
    return match.group(1) if match else stripped


def _build_org_detail(raw: dict[str, str]) -> OrgDetail:
    base, full = _normalize_faculty_id(raw.get('faculty', ''))
    fak = raw.get('shortFaculty') or ''
    faculty_en, fac = _FACULTY_EN_MAP.get(base, (f'Faculty of {base}', fak))

    raw_major = raw.get('major') or raw.get('studyProgram') or raw.get('study_program') or ''
    major_match = _MAJOR_SPLIT_RE.match(raw_major)
    prodi = (major_match.group(1) if major_match else raw_major).strip()
    major_en = (
        major_match.group(2) if major_match and major_match.group(2) else prodi
    ).strip()

    educational_program = (
        raw.get('program') or raw.get('educational_program') or raw.get('programType') or ''
    )
    program_type = raw.get('programType') or _extract_program_type(educational_program)
    study_program = raw.get('studyProgram') or prodi

    return OrgDetail(
        fakultas=full,
        faculty=full,
        faculty_en=faculty_en,
        fak=fak,
        fac=fac,
        prodi=prodi,
        major=major_en,
        study_program=study_program,
        program_type=program_type,
        educational_program=educational_program,
    )


@lru_cache(maxsize=1)
def get_org_map() -> Mapping[str, OrgDetail]:
    """Load and cache the read-only UI organization code dictionary."""
    raw_catalog: dict[str, dict[str, str]] = json.loads(
        _ORG_DATA_PATH.read_text(encoding='utf-8')
    )
    resolved = {code: _build_org_detail(entry) for code, entry in raw_catalog.items()}
    return MappingProxyType(resolved)


def map_org_code(kd_org: str | None) -> OrgDetail | None:
    """Resolve a UI organization code to faculty/study program metadata, or None."""
    if not kd_org:
        return None
    return get_org_map().get(str(kd_org).strip())


def _canonical_faculty_label(base: str) -> str:
    if base == 'Ekonomi':
        base = 'Ekonomi & Bisnis'
    if base.startswith(('Fakultas', 'Sekolah', 'Program')):
        return base
    return f'Fakultas {base}'


@lru_cache(maxsize=1)
def get_ui_faculty_choices() -> tuple[str, ...]:
    """Return sorted unique canonical UI faculty names across all 18 faculties."""
    labels = {_canonical_faculty_label(base) for base in _FACULTY_EN_MAP}
    for detail in get_org_map().values():
        if detail.faculty:
            normalized = detail.faculty.replace('Fakultas Ekonomi', 'Fakultas Ekonomi & Bisnis')
            if normalized == 'Fakultas Ekonomi & Bisnis & Bisnis':
                normalized = 'Fakultas Ekonomi & Bisnis'
            labels.add(normalized)
    return tuple(sorted(labels))


@lru_cache(maxsize=1)
def get_study_programs_by_faculty() -> dict[str, list[str]]:
    """Return sorted study program lists keyed by canonical faculty name."""
    grouped: dict[str, set[str]] = {fac: set() for fac in get_ui_faculty_choices()}
    for detail in get_org_map().values():
        if not detail.faculty or not detail.study_program:
            continue
        fac = detail.faculty
        if fac == 'Fakultas Ekonomi':
            fac = 'Fakultas Ekonomi & Bisnis'
        grouped.setdefault(fac, set()).add(detail.study_program)
    return {fac: sorted(programs) for fac, programs in grouped.items()}


@lru_cache(maxsize=1)
def all_study_programs() -> list[str]:
    """Return sorted unique list of all UI study programs for autofill."""
    programs: set[str] = set()
    for prodi_list in get_study_programs_by_faculty().values():
        programs.update(prodi_list)
    return sorted(programs)
