import logging
from typing import Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.ai.clinical_engine import ClinicalIntelligenceEngine, DEPARTMENT_WORKUPS
from app.database.hospital_directory_seed import STARTER_HOSPITAL_DIRECTORY
from app.models.hospital import Department, Hospital, HospitalHealthIssue, Treatment

logger = logging.getLogger(__name__)

ALL_CLINICAL_DEPARTMENTS: List[str] = list(DEPARTMENT_WORKUPS.keys())
FULL_COVERAGE_ISSUE_COUNT = 433
SET_A_ISSUES = set(range(1, 218))
SET_B_ISSUES = set(range(218, 434))


def _directory_ranks() -> Dict[Tuple[str, str], int]:
    """Build the workbook's city-specific hospital order."""
    ranks: Dict[Tuple[str, str], int] = {}
    city_counts: Dict[str, int] = {}
    for _, city, _, name, _, _ in STARTER_HOSPITAL_DIRECTORY:
        city_key = city.strip().lower()
        city_counts[city_key] = city_counts.get(city_key, 0) + 1
        ranks[(city_key, name.strip().lower())] = city_counts[city_key]
    return ranks


DIRECTORY_RANKS = _directory_ranks()


def planned_issue_numbers(hospital: Hospital) -> Optional[Set[int]]:
    """Return the workbook allocation for a supplied-directory hospital.

    The first five hospitals in each city receive all 433 issues. Subsequent
    hospitals alternate Set A (1–217) and Set B (218–433). This is a planning
    route only; it does not establish that a provider offers a service.
    """
    key = ((hospital.city or "").strip().lower(), (hospital.name or "").strip().lower())
    rank = DIRECTORY_RANKS.get(key)
    if rank is None:
        return None
    if rank <= 5:
        return set(range(1, FULL_COVERAGE_ISSUE_COUNT + 1))
    return SET_A_ISSUES if (rank - 6) % 2 == 0 else SET_B_ISSUES


def get_departments_for_hospital_type(hospital_type: str, hospital_name: str = "") -> List[str]:
    """Determines the clinical departments supported by each hospital type."""
    ht = (hospital_type or "").lower()
    hn = (hospital_name or "").lower()

    if "eye" in ht or "eye" in hn or "nethralaya" in hn:
        return ["Ophthalmology", "General Medicine"]
    if "orthop" in ht or ("ortho" in hn and "multi" not in ht):
        return ["Orthopedics", "Emergency & Trauma", "General Medicine"]
    if "diabetes" in ht or "diabetes" in hn:
        return ["Endocrinology", "General Medicine", "Ophthalmology", "Neurology & Psychiatry"]
    if "cardiac specialty" in ht or "jayadeva" in hn:
        return ["Cardiology", "Emergency & Trauma", "General Medicine"]
    if "cancer" in ht or "oncology" in hn:
        return ["Oncology", "Hematology & Immunology", "General Medicine"]
    if "kidney" in ht:
        return ["Nephrology & Urology", "Urology & Andrology", "General Medicine"]
    if "neuroscience" in ht or "nimhans" in hn:
        return ["Neurology & Psychiatry", "Sleep & Lifestyle Medicine", "Emergency & Trauma", "General Medicine"]
    if "children" in ht and "women" not in ht:
        return ["Pediatrics", "Infectious Diseases", "Emergency & Trauma", "General Medicine"]
    if "maternity" in ht or "women" in ht:
        return ["Obstetrics & Gynecology", "Pediatrics", "Reproductive & Sexual Health", "General Medicine"]
    if "ayurveda" in ht:
        return ["General Medicine", "Orthopedics", "Dermatology", "Gastroenterology", "Sleep & Lifestyle Medicine", "Endocrinology"]

    if any(k in ht for k in ["multispecial", "multi-special", "super-special", "super special", "teaching", "government", "medical /", "general hospital"]):
        return list(ALL_CLINICAL_DEPARTMENTS)

    # General hospitals, community hospitals, nursing homes, medical centres
    return [
        "General Medicine",
        "Pediatrics",
        "ENT",
        "Pulmonology",
        "Gastroenterology",
        "Dermatology",
        "Orthopedics",
        "Cardiology",
        "Nephrology & Urology",
        "Endocrinology",
        "Neurology & Psychiatry",
        "Infectious Diseases",
        "Emergency & Trauma",
        "Obstetrics & Gynecology",
        "Urology & Andrology",
        "Reproductive & Sexual Health",
        "Hematology & Immunology",
        "Ophthalmology",
        "Dentistry",
        "Sleep & Lifestyle Medicine",
    ]


def assign_health_issues_to_all_hospitals(db: Session, force_rebuild: bool = False) -> Dict[str, int]:
    """
    Applies the supplied workbook's 433-issue allocation plan to its hospital
    directory. The clinical rows are navigation guidance, never confirmation of
    a provider's services or booking availability.
    """
    issues = ClinicalIntelligenceEngine.get_all_health_issues()
    hospitals = db.query(Hospital).all()

    if not hospitals:
        return {"hospitals": 0, "issues_assigned": 0, "departments_created": 0, "treatments_created": 0}

    existing_issue_numbers: Dict[int, Set[int]] = {}
    for hospital_id, issue_no in db.query(HospitalHealthIssue.hospital_id, HospitalHealthIssue.issue_no).all():
        existing_issue_numbers.setdefault(hospital_id, set()).add(issue_no)

    # Reconcile older development databases that used inferred hospital-type
    # coverage rather than the workbook's explicit full / alternating sets.
    expected_by_hospital: Dict[int, Set[int]] = {}
    target_hospitals: List[Hospital] = []
    for hospital in hospitals:
        expected = planned_issue_numbers(hospital)
        if expected is None:
            continue
        expected_by_hospital[hospital.id] = expected
        if force_rebuild or existing_issue_numbers.get(hospital.id, set()) != expected:
            target_hospitals.append(hospital)

    if not target_hospitals:
        return {
            "hospitals": len(expected_by_hospital),
            "issues_assigned": sum(len(issue_numbers) for issue_numbers in expected_by_hospital.values()),
            "departments_created": 0,
            "treatments_created": 0,
        }

    db.query(HospitalHealthIssue).filter(
        HospitalHealthIssue.hospital_id.in_([hospital.id for hospital in target_hospitals])
    ).delete(synchronize_session=False)
    db.commit()

    # Index issues by department
    issues_by_dept: Dict[str, List[dict]] = {}
    for iss in issues:
        issues_by_dept.setdefault(iss["department_name"], []).append(iss)

    depts_created = 0
    treatments_created = 0
    hhi_mappings: List[dict] = []

    for h in target_hospitals:
        allocated_issue_numbers = expected_by_hospital[h.id]
        supported_depts = get_departments_for_hospital_type(h.hospital_type, h.name)
        existing_depts = {d.name.strip().lower(): d for d in (h.departments or [])}

        # Populate departments & core treatments if missing
        for dept_name in supported_depts:
            dept_obj = existing_depts.get(dept_name.lower())
            if not dept_obj:
                dept_obj = Department(
                    hospital_id=h.id,
                    name=dept_name,
                    description=f"{dept_name} specialist unit at {h.name}",
                    available=True,
                    emergency_available=bool(h.emergency_available or dept_name in {"Emergency & Trauma", "Cardiology"}),
                    verified_by_admin=bool(h.verified_by_mednexora),
                )
                db.add(dept_obj)
                db.flush()
                existing_depts[dept_name.lower()] = dept_obj
                depts_created += 1

            # Seed key treatments for this department from the Excel issues + department workup
            if not dept_obj.treatments:
                dept_issues = [
                    issue for issue in issues_by_dept.get(dept_name, [])
                    if issue["issue_no"] in allocated_issue_numbers
                ][:3]
                workup_names = DEPARTMENT_WORKUPS.get(dept_name, [])
                seen_t: Set[str] = set()
                for t_name in workup_names:
                    seen_t.add(t_name.lower())
                    db.add(Treatment(
                        department_id=dept_obj.id,
                        hospital_id=h.id,
                        treatment_name=t_name,
                        description=f"{t_name} provided by {dept_name} department at {h.name}",
                        treatment_category="Clinical Protocol",
                        emergency_supported=(dept_name in {"Emergency & Trauma", "Cardiology"}),
                        appointment_required=(dept_name != "Emergency & Trauma"),
                        available=True,
                    ))
                    treatments_created += 1
                for iss in dept_issues:
                    t_label = f"{iss['health_issue']} Treatment"
                    if t_label.lower() not in seen_t:
                        seen_t.add(t_label.lower())
                        db.add(Treatment(
                            department_id=dept_obj.id,
                            hospital_id=h.id,
                            treatment_name=t_label,
                            description=iss["usual_treatment"],
                            treatment_category=iss["category"],
                            emergency_supported=iss["is_emergency"],
                            appointment_required=not iss["is_emergency"],
                            available=True,
                        ))
                        treatments_created += 1

        # Use the allocation set exactly as supplied in the workbook. Department
        # capability and appointment availability are separately verified at booking.
        for iss in issues:
            if iss["issue_no"] in allocated_issue_numbers:
                hhi_mappings.append({
                    "hospital_id": h.id,
                    "issue_no": iss["issue_no"],
                    "category": iss["category"],
                    "health_issue": iss["health_issue"],
                    "department_name": iss["department_name"],
                    "treatment_provided": iss["usual_treatment"],
                    "initial_care": iss["initial_care"],
                    "urgency": iss["urgency"],
                })

    db.commit()
    if hhi_mappings:
        # Insert in batches for optimal SQLite performance
        batch_size = 5000
        for i in range(0, len(hhi_mappings), batch_size):
            db.bulk_insert_mappings(HospitalHealthIssue, hhi_mappings[i : i + batch_size])
        db.commit()

    logger.info(
        "Clinical health-issue assignment complete: %d hospitals processed, %d issue-treatment assignments, %d departments, %d treatments created.",
        len(target_hospitals),
        len(hhi_mappings),
        depts_created,
        treatments_created,
    )
    return {
        "hospitals": len(target_hospitals),
        "issues_assigned": len(hhi_mappings),
        "departments_created": depts_created,
        "treatments_created": treatments_created,
    }
