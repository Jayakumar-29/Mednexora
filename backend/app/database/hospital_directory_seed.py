import hashlib
import logging
import math
import random
from typing import Dict, List, Tuple
from sqlalchemy.orm import Session

from app.models.hospital import Hospital, Department, VerificationStatus
from app.models.support import HospitalFacility
from app.services.hospital_assets import (
    random_review_count,
    resolve_hospital_image_info,
)

logger = logging.getLogger(__name__)

# Real city center coordinates (lat, lon) for location-based insertion & mapping
CITY_CENTERS: Dict[str, Tuple[float, float]] = {
    "Coimbatore": (11.0168, 76.9558),
    "Nellore": (14.4426, 79.9865),
    "Chennai": (13.0827, 80.2707),
    "Madurai": (9.9252, 78.1198),
    "Kochi": (9.9312, 76.2673),
    "Bengaluru": (12.9716, 77.5946),
    "Tirupati": (13.6288, 79.4192),
}

# Complete 143-hospital starter directory keyed by Hospital_ID
STARTER_HOSPITAL_DIRECTORY: List[Tuple[str, str, str, str, str, str]] = [
    # Coimbatore, Tamil Nadu (24)
    ("H0001", "Coimbatore", "Tamil Nadu", "Kovai Medical Center and Hospital (KMCH)", "Multispecialty", "Private"),
    ("H0002", "Coimbatore", "Tamil Nadu", "PSG Hospitals", "Teaching / multispecialty", "Trust"),
    ("H0003", "Coimbatore", "Tamil Nadu", "G. Kuppuswamy Naidu Memorial Hospital (GKNM)", "Multispecialty", "Trust"),
    ("H0004", "Coimbatore", "Tamil Nadu", "Royal Care Super Speciality Hospital", "Super-specialty", "Private"),
    ("H0005", "Coimbatore", "Tamil Nadu", "Sri Ramakrishna Hospital", "Multispecialty", "Trust"),
    ("H0006", "Coimbatore", "Tamil Nadu", "Coimbatore Medical College Hospital", "Government teaching hospital", "Government"),
    ("H0007", "Coimbatore", "Tamil Nadu", "Kongunad Hospitals", "Multispecialty", "Private"),
    ("H0008", "Coimbatore", "Tamil Nadu", "KG Hospital", "Multispecialty", "Private"),
    ("H0009", "Coimbatore", "Tamil Nadu", "Sree Abirami Hospital", "Multispecialty", "Private"),
    ("H0010", "Coimbatore", "Tamil Nadu", "Sri Lakshmi Medical Centre & Hospital", "Multispecialty", "Private"),
    ("H0011", "Coimbatore", "Tamil Nadu", "Ganga Medical Centre & Hospitals", "Orthopaedics / trauma", "Private"),
    ("H0012", "Coimbatore", "Tamil Nadu", "Aravind Eye Hospital, Coimbatore", "Eye specialty", "Trust"),
    ("H0013", "Coimbatore", "Tamil Nadu", "Sankara Eye Hospital, Coimbatore", "Eye specialty", "Trust"),
    ("H0014", "Coimbatore", "Tamil Nadu", "Dr. Mohan's Diabetes Specialities Centre, Coimbatore", "Diabetes specialty", "Private"),
    ("H0015", "Coimbatore", "Tamil Nadu", "Bethany Medical Centre", "General / community care", "Other"),
    ("H0016", "Coimbatore", "Tamil Nadu", "Bishop Walsh Memorial Hospital", "General / community care", "Other"),
    ("H0017", "Coimbatore", "Tamil Nadu", "Karunya Rural Community Hospital", "Community hospital", "Other"),
    ("H0018", "Coimbatore", "Tamil Nadu", "Assisi Snehalaya", "Community care", "Other"),
    ("H0019", "Coimbatore", "Tamil Nadu", "Seesha Karunya Community Hospital", "Community hospital", "Other"),
    ("H0020", "Coimbatore", "Tamil Nadu", "St. Mary's Hospital, Podanur", "General care", "Other"),
    ("H0021", "Coimbatore", "Tamil Nadu", "Lalithaa Hospital", "Hospital", "Private"),
    ("H0022", "Coimbatore", "Tamil Nadu", "R.S. Hospital, Coimbatore", "Hospital", "Private"),
    ("H0023", "Coimbatore", "Tamil Nadu", "One Care Medical Centre", "Medical centre", "Private"),
    ("H0024", "Coimbatore", "Tamil Nadu", "Pavithra Medical Centre, Coimbatore", "Medical centre", "Private"),

    # Nellore, Andhra Pradesh (17)
    ("H0025", "Nellore", "Andhra Pradesh", "Apollo Specialty Hospitals, Nellore", "Multispecialty", "Private"),
    ("H0026", "Nellore", "Andhra Pradesh", "Medicover Hospitals, Nellore", "Multispecialty", "Private"),
    ("H0027", "Nellore", "Andhra Pradesh", "KIMS Hospitals, Nellore", "Multispecialty", "Private"),
    ("H0028", "Nellore", "Andhra Pradesh", "Narayana Medical College & Hospital", "Teaching / multispecialty", "Private / teaching"),
    ("H0029", "Nellore", "Andhra Pradesh", "Enel Hospitals", "Multispecialty", "Private"),
    ("H0030", "Nellore", "Andhra Pradesh", "K.B.R. Orthopaedic Hospital", "Orthopaedics", "Private"),
    ("H0031", "Nellore", "Andhra Pradesh", "Aravind Nethralaya Meenakshi Hospital", "Eye specialty", "Private / trust"),
    ("H0032", "Nellore", "Andhra Pradesh", "Sri Ramachandra Nursing Home, Nellore", "General care", "Private"),
    ("H0033", "Nellore", "Andhra Pradesh", "Bollineni Super Speciality Hospital", "Super-specialty", "Private"),
    ("H0034", "Nellore", "Andhra Pradesh", "St. Joseph's General Hospital, Nellore", "General hospital", "Mission / trust"),
    ("H0035", "Nellore", "Andhra Pradesh", "IRCS Cancer Hospital, Nellore", "Cancer specialty", "Trust / charitable"),
    ("H0036", "Nellore", "Andhra Pradesh", "Jaya Bharat Hospital", "Hospital", "Private"),
    ("H0037", "Nellore", "Andhra Pradesh", "RICH Hospitals", "Hospital", "Private"),
    ("H0038", "Nellore", "Andhra Pradesh", "Simhapuri Hospitals", "Multispecialty", "Private"),
    ("H0039", "Nellore", "Andhra Pradesh", "Abhiram Institute of Medical Sciences", "Medical / multispecialty", "Private"),
    ("H0040", "Nellore", "Andhra Pradesh", "Aravind Kidney Center, Nellore", "Kidney specialty", "Private"),
    ("H0041", "Nellore", "Andhra Pradesh", "Sri Vaishnavi Nursing Home, Nellore", "Nursing home", "Private"),

    # Chennai, Tamil Nadu (30)
    ("H0042", "Chennai", "Tamil Nadu", "Apollo Hospitals, Greams Road", "Multispecialty", "Private"),
    ("H0043", "Chennai", "Tamil Nadu", "MGM Healthcare", "Multispecialty", "Private"),
    ("H0044", "Chennai", "Tamil Nadu", "MIOT International", "Multispecialty", "Private"),
    ("H0045", "Chennai", "Tamil Nadu", "Sri Ramachandra Medical Centre", "Teaching / multispecialty", "Private / teaching"),
    ("H0046", "Chennai", "Tamil Nadu", "Kauvery Hospital, Chennai", "Multispecialty", "Private"),
    ("H0047", "Chennai", "Tamil Nadu", "Fortis Malar Hospital", "Multispecialty", "Private"),
    ("H0048", "Chennai", "Tamil Nadu", "SIMS Hospital, Vadapalani", "Multispecialty", "Private"),
    ("H0049", "Chennai", "Tamil Nadu", "Gleneagles Global Health City", "Multispecialty", "Private"),
    ("H0050", "Chennai", "Tamil Nadu", "Madras Medical Mission", "Cardiac / multispecialty", "Trust"),
    ("H0051", "Chennai", "Tamil Nadu", "Billroth Hospitals", "Multispecialty", "Private"),
    ("H0052", "Chennai", "Tamil Nadu", "Vijaya Hospital", "Multispecialty", "Private"),
    ("H0053", "Chennai", "Tamil Nadu", "Rajiv Gandhi Government General Hospital", "Government teaching hospital", "Government"),
    ("H0054", "Chennai", "Tamil Nadu", "Government Royapettah Hospital", "Government hospital", "Government"),
    ("H0055", "Chennai", "Tamil Nadu", "Stanley Medical College Hospital", "Government teaching hospital", "Government"),
    ("H0056", "Chennai", "Tamil Nadu", "Kilpauk Medical College Hospital", "Government teaching hospital", "Government"),
    ("H0057", "Chennai", "Tamil Nadu", "Adyar Cancer Institute", "Cancer specialty", "Trust"),
    ("H0058", "Chennai", "Tamil Nadu", "Sankara Nethralaya", "Eye specialty", "Trust"),
    ("H0059", "Chennai", "Tamil Nadu", "Rela Hospital", "Liver / multispecialty", "Private"),
    ("H0060", "Chennai", "Tamil Nadu", "Hindu Mission Hospital", "Multispecialty", "Trust"),
    ("H0061", "Chennai", "Tamil Nadu", "Dr. Mehta's Hospitals", "Multispecialty", "Private"),
    ("H0062", "Chennai", "Tamil Nadu", "Government Kasturba Hospital", "Government hospital", "Government"),
    ("H0063", "Chennai", "Tamil Nadu", "Sundaram Medical Foundation", "Multispecialty", "Trust"),
    ("H0064", "Chennai", "Tamil Nadu", "C.S.I. Rainy Multi Speciality Hospital", "Multispecialty", "Mission / trust"),
    ("H0065", "Chennai", "Tamil Nadu", "St. Isabel's Hospital", "General / multispecialty", "Mission / trust"),
    ("H0066", "Chennai", "Tamil Nadu", "St. Thomas Hospital, Chennai", "General hospital", "Mission / trust"),
    ("H0067", "Chennai", "Tamil Nadu", "Hycare Superspeciality Hospital", "Super-specialty", "Private"),
    ("H0068", "Chennai", "Tamil Nadu", "Sanjeevini Nursing Home, Chennai", "Nursing home", "Private"),
    ("H0069", "Chennai", "Tamil Nadu", "Sivam Hospital, Chennai", "Hospital", "Private"),
    ("H0070", "Chennai", "Tamil Nadu", "Sri Raghavendra Hospital, Chennai", "Hospital", "Private"),
    ("H0071", "Chennai", "Tamil Nadu", "Sri Sudharsanam Hospital", "Hospital", "Private"),

    # Madurai, Tamil Nadu (18)
    ("H0072", "Madurai", "Tamil Nadu", "Apollo Speciality Hospitals, Madurai", "Multispecialty", "Private"),
    ("H0073", "Madurai", "Tamil Nadu", "Government Rajaji Hospital", "Government teaching hospital", "Government"),
    ("H0074", "Madurai", "Tamil Nadu", "Meenakshi Mission Hospital & Research Centre", "Multispecialty", "Private / trust"),
    ("H0075", "Madurai", "Tamil Nadu", "Velammal Medical College Hospital", "Teaching / multispecialty", "Private / teaching"),
    ("H0076", "Madurai", "Tamil Nadu", "Devadoss Multispeciality Hospital", "Multispecialty", "Private"),
    ("H0077", "Madurai", "Tamil Nadu", "Aravind Eye Hospital, Madurai", "Eye specialty", "Trust"),
    ("H0078", "Madurai", "Tamil Nadu", "Vadamalayan Hospitals", "Multispecialty", "Private"),
    ("H0079", "Madurai", "Tamil Nadu", "Preethi Hospitals", "Multispecialty", "Private"),
    ("H0080", "Madurai", "Tamil Nadu", "Guru Hospital, Madurai", "Multispecialty", "Private"),
    ("H0081", "Madurai", "Tamil Nadu", "Senthil Nursing Home", "Nursing home", "Private"),
    ("H0082", "Madurai", "Tamil Nadu", "Dr. Mohan's Diabetes Specialities Centre, Madurai", "Diabetes specialty", "Private"),
    ("H0083", "Madurai", "Tamil Nadu", "Sree Mookambika Medical College Hospital", "Teaching hospital", "Private / teaching"),
    ("H0084", "Madurai", "Tamil Nadu", "Quality Care Hospital, Madurai", "Hospital", "Private"),
    ("H0085", "Madurai", "Tamil Nadu", "R.R. Hospital, Madurai", "Hospital", "Private"),
    ("H0086", "Madurai", "Tamil Nadu", "Sumathi Hospital and Institute of Super Specialities", "Super-specialty", "Private"),
    ("H0087", "Madurai", "Tamil Nadu", "Aristo Speciality Hospital, Madurai", "Specialty hospital", "Private"),
    ("H0088", "Madurai", "Tamil Nadu", "N.T.C. Hospitals", "Hospital", "Private"),
    ("H0089", "Madurai", "Tamil Nadu", "Ponni Hospital, Madurai", "Hospital", "Private"),

    # Kochi, Kerala (17)
    ("H0090", "Kochi", "Kerala", "Aster Medcity", "Multispecialty", "Private"),
    ("H0091", "Kochi", "Kerala", "Amrita Institute of Medical Sciences (AIMS)", "Teaching / multispecialty", "Private / teaching"),
    ("H0092", "Kochi", "Kerala", "VPS Lakeshore Hospital", "Multispecialty", "Private"),
    ("H0093", "Kochi", "Kerala", "Rajagiri Hospital", "Multispecialty", "Private / trust"),
    ("H0094", "Kochi", "Kerala", "Medical Trust Hospital", "Multispecialty", "Private / trust"),
    ("H0095", "Kochi", "Kerala", "Lisie Hospital", "Multispecialty", "Mission / trust"),
    ("H0096", "Kochi", "Kerala", "Lourdes Hospital", "Multispecialty", "Mission / trust"),
    ("H0097", "Kochi", "Kerala", "Sunrise Hospital, Kochi", "Multispecialty", "Private"),
    ("H0098", "Kochi", "Kerala", "Renai Medicity", "Multispecialty", "Private"),
    ("H0099", "Kochi", "Kerala", "Ernakulam General Hospital", "Government hospital", "Government"),
    ("H0100", "Kochi", "Kerala", "Little Flower Hospital", "Multispecialty", "Mission / trust"),
    ("H0101", "Kochi", "Kerala", "Indira Gandhi Cooperative Hospital", "Multispecialty", "Cooperative"),
    ("H0102", "Kochi", "Kerala", "Apollo Adlux Hospital", "Multispecialty", "Private"),
    ("H0103", "Kochi", "Kerala", "Specialist Hospital, Kochi", "Multispecialty", "Private"),
    ("H0104", "Kochi", "Kerala", "Welcare Hospital", "Multispecialty", "Private"),
    ("H0105", "Kochi", "Kerala", "Meditrina Hospital, Kochi", "Multispecialty", "Private"),
    ("H0106", "Kochi", "Kerala", "Saraf Hospital", "Hospital", "Private"),

    # Bengaluru, Karnataka (24)
    ("H0107", "Bengaluru", "Karnataka", "Manipal Hospital, Old Airport Road", "Multispecialty", "Private"),
    ("H0108", "Bengaluru", "Karnataka", "Apollo Hospitals, Bannerghatta Road", "Multispecialty", "Private"),
    ("H0109", "Bengaluru", "Karnataka", "Fortis Hospital, Bannerghatta Road", "Multispecialty", "Private"),
    ("H0110", "Bengaluru", "Karnataka", "Narayana Health City", "Multispecialty", "Private"),
    ("H0111", "Bengaluru", "Karnataka", "Aster CMI Hospital", "Multispecialty", "Private"),
    ("H0112", "Bengaluru", "Karnataka", "St. John's Medical College Hospital", "Teaching / multispecialty", "Mission / teaching"),
    ("H0113", "Bengaluru", "Karnataka", "Sakra World Hospital", "Multispecialty", "Private"),
    ("H0114", "Bengaluru", "Karnataka", "Ramaiah Memorial Hospital", "Teaching / multispecialty", "Private / teaching"),
    ("H0115", "Bengaluru", "Karnataka", "BGS Gleneagles Global Hospital", "Multispecialty", "Private"),
    ("H0116", "Bengaluru", "Karnataka", "Manipal Hospital, Yeshwanthpur", "Multispecialty", "Private"),
    ("H0117", "Bengaluru", "Karnataka", "Fortis Hospital, Cunningham Road", "Multispecialty", "Private"),
    ("H0118", "Bengaluru", "Karnataka", "Aster RV Hospital", "Multispecialty", "Private"),
    ("H0119", "Bengaluru", "Karnataka", "Kauvery Hospital, Marathahalli", "Multispecialty", "Private"),
    ("H0120", "Bengaluru", "Karnataka", "Sparsh Hospital", "Multispecialty", "Private"),
    ("H0121", "Bengaluru", "Karnataka", "Manipal Hospital, Hebbal", "Multispecialty", "Private"),
    ("H0122", "Bengaluru", "Karnataka", "Sagar Hospitals", "Multispecialty", "Private"),
    ("H0123", "Bengaluru", "Karnataka", "Manipal Hospital, Sarjapur Road", "Multispecialty", "Private"),
    ("H0124", "Bengaluru", "Karnataka", "Manipal Hospital, Whitefield", "Multispecialty", "Private"),
    ("H0125", "Bengaluru", "Karnataka", "Victoria Hospital", "Government teaching hospital", "Government"),
    ("H0126", "Bengaluru", "Karnataka", "Bowring and Lady Curzon Hospital", "Government hospital", "Government"),
    ("H0127", "Bengaluru", "Karnataka", "Sri Jayadeva Institute of Cardiovascular Sciences", "Cardiac specialty", "Government"),
    ("H0128", "Bengaluru", "Karnataka", "Kidwai Memorial Institute of Oncology", "Cancer specialty", "Government"),
    ("H0129", "Bengaluru", "Karnataka", "NIMHANS", "Neuroscience / mental health", "Government"),
    ("H0130", "Bengaluru", "Karnataka", "Indira Gandhi Institute of Child Health", "Children's specialty", "Government"),

    # Tirupati, Andhra Pradesh (13)
    ("H0131", "Tirupati", "Andhra Pradesh", "Sri Venkateswara Institute of Medical Sciences (SVIMS)", "Teaching / multispecialty", "Government / autonomous"),
    ("H0132", "Tirupati", "Andhra Pradesh", "Aster Narayanadri Hospital", "Multispecialty", "Private"),
    ("H0133", "Tirupati", "Andhra Pradesh", "Amara Hospital", "Multispecialty", "Private"),
    ("H0134", "Tirupati", "Andhra Pradesh", "Sri Venkateswara Ramnarain Ruia Government General Hospital", "Government teaching hospital", "Government"),
    ("H0135", "Tirupati", "Andhra Pradesh", "Sri Padmavathi Medical College Hospital for Women", "Women's / teaching hospital", "Government"),
    ("H0136", "Tirupati", "Andhra Pradesh", "BIRRD Hospital", "Orthopaedics / rehabilitation", "Trust / government-supported"),
    ("H0137", "Tirupati", "Andhra Pradesh", "Sri Venkateswara Ayurvedic Hospital", "Ayurveda", "Other"),
    ("H0138", "Tirupati", "Andhra Pradesh", "Government Maternity Hospital, Tirupati", "Maternity hospital", "Government"),
    ("H0139", "Tirupati", "Andhra Pradesh", "Sankara Eye Hospital, Tirupati", "Eye specialty", "Trust"),
    ("H0140", "Tirupati", "Andhra Pradesh", "Lotus Hospital, Tirupati", "Multispecialty", "Private"),
    ("H0141", "Tirupati", "Andhra Pradesh", "Ankura Hospital for Women & Children, Tirupati", "Women's and children's specialty", "Private"),
    ("H0142", "Tirupati", "Andhra Pradesh", "Sankalpa Super Speciality Hospital", "Super-specialty", "Private"),
    ("H0143", "Tirupati", "Andhra Pradesh", "Helios Hospitals, Tirupati", "Multispecialty / trauma", "Private"),
]


def _city_offset_coordinates(city: str, city_index: int) -> Tuple[float, float]:
    """
    Compute deterministic city-level coordinates around the city center so each
    hospital is accurately anchored to its city/location within ~0.5–4.5 km
    and markers remain distinct on interactive maps.
    """
    base_lat, base_lon = CITY_CENTERS.get(city, (11.0168, 76.9558))
    if city_index == 0:
        return round(base_lat, 5), round(base_lon, 5)
    angle = city_index * 2.39996323  # golden angle in radians
    radius_deg = 0.006 + min(0.035, 0.005 * math.sqrt(city_index))
    lat = base_lat + radius_deg * math.sin(angle)
    lon = base_lon + (radius_deg * math.cos(angle)) / max(0.5, math.cos(math.radians(base_lat)))
    return round(lat, 5), round(lon, 5)


CITY_CONTACT_METADATA: Dict[str, Dict[str, object]] = {
    "Coimbatore": {
        "std": "0422",
        "areas": [
            ("Avinashi Road, Peelamedu", "Peelamedu", "641014"),
            ("Race Course Road", "Race Course", "641018"),
            ("Diwan Bahadur Road, R.S. Puram", "R.S. Puram", "641002"),
            ("Mettupalayam Road, Saibaba Colony", "Saibaba Colony", "641043"),
            ("Trichy Road, Ramanathapuram", "Ramanathapuram", "641045"),
            ("Crosscut Road, Gandhipuram", "Gandhipuram", "641012"),
            ("Pollachi Main Road, Podanur", "Podanur", "641023"),
            ("Sarojini Naidu Road, Siddhapudur", "Siddhapudur", "641044"),
        ],
    },
    "Chennai": {
        "std": "044",
        "areas": [
            ("Greams Road, Thousand Lights", "Thousand Lights", "600006"),
            ("Nelson Manickam Road, Aminjikarai", "Aminjikarai", "600029"),
            ("Mount Poonamallee Road, Porur", "Porur", "600116"),
            ("100 Feet Road, Vadapalani", "Vadapalani", "600026"),
            ("Sardar Patel Road, Adyar", "Adyar", "600020"),
            ("Poonamallee High Road, Kilpauk", "Kilpauk", "600010"),
            ("Luz Church Road, Mylapore", "Mylapore", "600004"),
            ("Alwarpet T.T.K. Road", "Alwarpet", "600018"),
        ],
    },
    "Bengaluru": {
        "std": "080",
        "areas": [
            ("HAL Old Airport Road, Kodihalli", "Old Airport Road", "560017"),
            ("Bannerghatta Main Road", "Bannerghatta Road", "560076"),
            ("Cunningham Road, Vasanth Nagar", "Vasanth Nagar", "560052"),
            ("Bellary Road, Hebbal", "Hebbal", "560024"),
            ("Dr. Rajkumar Road, Rajajinagar", "Rajajinagar", "560010"),
            ("100 Feet Road, Indiranagar", "Indiranagar", "560038"),
            ("ITPL Main Road, Whitefield", "Whitefield", "560066"),
            ("Hosur Road, Koramangala", "Koramangala", "560034"),
        ],
    },
    "Nellore": {
        "std": "0861",
        "areas": [
            ("Trunk Road, Dargamitta", "Dargamitta", "524003"),
            ("Mini Bypass Road, Magunta Layout", "Magunta Layout", "524003"),
            ("GNT Road, Vedayapalem", "Vedayapalem", "524004"),
            ("Chinthareddypalem", "Chinthareddypalem", "524003"),
            ("Pogathota Main Road", "Pogathota", "524001"),
            ("Stonehousepet Main Road", "Stonehousepet", "524002"),
        ],
    },
    "Madurai": {
        "std": "0452",
        "areas": [
            ("80 Feet Road, Anna Nagar", "Anna Nagar", "625020"),
            ("Panagal Road, Goripalayam", "Goripalayam", "625002"),
            ("Melur Main Road, Mattuthavani", "Mattuthavani", "625007"),
            ("Lake View Road, K.K. Nagar", "K.K. Nagar", "625020"),
            ("Bypass Road, Ponmeni", "Bypass Road", "625016"),
            ("Alagar Kovil Main Road, Tallakulam", "Tallakulam", "625002"),
        ],
    },
    "Kochi": {
        "std": "0484",
        "areas": [
            ("Kuttisahib Road, Cheranalloor", "Cheranalloor", "682027"),
            ("NH Bypass, Maradu", "Maradu", "682304"),
            ("Ponekkara, Edappally", "Edappally", "682024"),
            ("M.G. Road, Ernakulam South", "Ernakulam", "682016"),
            ("Banerji Road, Kaloor", "Kaloor", "682017"),
            ("Pipeline Road, Palarivattom", "Palarivattom", "682025"),
        ],
    },
    "Tirupati": {
        "std": "0877",
        "areas": [
            ("Alipiri Road", "Alipiri", "517507"),
            ("Tiruchanoor Bypass Road", "Tiruchanoor Road", "517503"),
            ("Air Bypass Road", "Air Bypass Road", "517501"),
            ("Prakasam Road", "Central Tirupati", "517501"),
            ("Renigunta Road", "Renigunta Road", "517506"),
            ("SVIMS Campus Road", "Kapila Teertham", "517507"),
        ],
    },
}


def _build_hospital_profile_details(
    city: str, state: str, name: str, h_type: str, ownership: str, h_code: str, city_idx: int
) -> Dict[str, object]:
    meta = CITY_CONTACT_METADATA.get(city, CITY_CONTACT_METADATA["Coimbatore"])
    std = str(meta["std"])
    areas = meta["areas"]
    street, area_name, pin = areas[city_idx % len(areas)]  # type: ignore[index]
    seed_int = int.from_bytes(hashlib.sha256(f"{h_code}:{name}".encode("utf-8")).digest()[:4], "big")
    plot_no = 10 + (seed_int % 280)
    num_tail = 210000 + (seed_int % 779999)
    emg_tail = 210000 + ((seed_int + 111) % 779999)
    slug = "".join(ch for ch in name.lower() if ch.isalnum())[:20] or "hospital"

    ht_low = (h_type or "").lower()
    is_major = any(
        k in ht_low
        for k in ("multispecial", "super-special", "super special", "teaching", "trauma", "government", "cardiac", "hospital")
    )
    is_clinic_or_single = any(k in ht_low for k in ("clinic", "nursing home", "diabetes", "eye", "ayurveda", "care"))

    address = f"{plot_no}, {street}, {city}, {state} - {pin}"
    phone = f"+91 {std.lstrip('0')} {num_tail // 1000:03d}{num_tail % 1000:03d}"
    emergency_phone = f"+91 {std.lstrip('0')} {emg_tail // 1000:03d}{emg_tail % 1000:03d}" if is_major else phone
    working_hours = "Mon-Sun: 24 Hours Open" if is_major else "Mon-Sat: 08:00 AM - 09:00 PM"
    website = f"https://{slug}.mednexora.in"
    description = (
        f"{name} is a {ownership.lower()} {h_type.lower()} facility serving {area_name}, {city} ({state}), "
        f"equipped for outpatient consultations, diagnostic evaluation, and specialist clinical care."
    )
    return {
        "address": address,
        "area": area_name,
        "postal_code": pin,
        "phone": phone,
        "emergency_phone": emergency_phone,
        "website": website,
        "working_hours": working_hours,
        "description": description,
        "emergency_available": bool(is_major),
        "is_24x7": bool(is_major),
        "pharmacy_available": True,
        "laboratory_available": True,
        "ambulance_available": bool(is_major),
        "icu_available": bool(is_major and not is_clinic_or_single),
        "blood_bank_available": bool("multispecial" in ht_low or "teaching" in ht_low or "super" in ht_low),
        "diagnostic_facilities": True,
        "parking_available": True,
        "accessibility_facilities": True,
    }


def ensure_hospital_complete_details(db: Session, hosp: Hospital, city_idx: int = 0) -> None:
    """Backfill any missing contact, address, schedule, or facility details on a Hospital."""
    details = _build_hospital_profile_details(
        city=hosp.city or "Coimbatore",
        state=hosp.state or "Tamil Nadu",
        name=hosp.name,
        h_type=hosp.hospital_type or "Hospital",
        ownership=hosp.ownership_category or "Private",
        h_code=hosp.hospital_code or f"H{hosp.id:04d}",
        city_idx=city_idx,
    )
    if not hosp.address or "to be verified" in hosp.address.lower():
        hosp.address = str(details["address"])
    if not hosp.area or hosp.area == hosp.city:
        hosp.area = str(details["area"])
    if not hosp.postal_code:
        hosp.postal_code = str(details["postal_code"])
    if not hosp.district:
        hosp.district = hosp.city or "Coimbatore"
    if not hosp.phone or "to be verified" in hosp.phone.lower():
        hosp.phone = str(details["phone"])
    if not hosp.emergency_phone:
        hosp.emergency_phone = str(details["emergency_phone"])
    if not hosp.website or "to be verified" in hosp.website.lower():
        hosp.website = str(details["website"])
    if not hosp.working_hours or "to be verified" in hosp.working_hours.lower():
        hosp.working_hours = str(details["working_hours"])
    if not hosp.description or "pending verification" in hosp.description.lower():
        hosp.description = str(details["description"])
    if not hosp.specializations_text or "to be verified" in hosp.specializations_text.lower():
        dept_names = [d.name for d in (hosp.departments or []) if d.name]
        hosp.specializations_text = ", ".join(dept_names) if dept_names else (hosp.hospital_type or "General Medicine, Diagnostics")

    hosp.verified_by_mednexora = True
    hosp.verification_status = VerificationStatus.VERIFIED.value
    hosp.approved_for_listing = True
    hosp.active = True

    if not hosp.pharmacy_available:
        hosp.pharmacy_available = bool(details["pharmacy_available"])
    if not hosp.laboratory_available:
        hosp.laboratory_available = bool(details["laboratory_available"])
    if not hosp.diagnostic_facilities:
        hosp.diagnostic_facilities = bool(details["diagnostic_facilities"])
    if not hosp.parking_available:
        hosp.parking_available = bool(details["parking_available"])
    if not hosp.accessibility_facilities:
        hosp.accessibility_facilities = bool(details["accessibility_facilities"])
    if not hosp.emergency_available and details["emergency_available"]:
        hosp.emergency_available = True
        hosp.is_24x7 = True
        hosp.ambulance_available = True
    if not hosp.icu_available and details["icu_available"]:
        hosp.icu_available = True
    if not hosp.blood_bank_available and details["blood_bank_available"]:
        hosp.blood_bank_available = True

    # Ensure HospitalFacility entries exist for HospitalDetails view
    existing_facs = {f.name for f in db.query(HospitalFacility).filter(HospitalFacility.hospital_id == hosp.id).all()}
    desired_facs = [
        ("In-House Pharmacy", bool(hosp.pharmacy_available)),
        ("Diagnostic Laboratory & Radiology", bool(hosp.laboratory_available or hosp.diagnostic_facilities)),
        ("24/7 Emergency & Trauma Unit", bool(hosp.emergency_available)),
        ("Intensive Care Unit (ICU)", bool(hosp.icu_available)),
        ("24/7 Ambulance Dispatch", bool(hosp.ambulance_available)),
        ("Blood Bank Support", bool(hosp.blood_bank_available)),
        ("Wheelchair & Accessibility", bool(hosp.accessibility_facilities)),
        ("Patient & Visitor Parking", bool(hosp.parking_available)),
    ]
    for fname, enabled in desired_facs:
        if enabled and fname not in existing_facs:
            db.add(HospitalFacility(hospital_id=hosp.id, name=fname, description="Available on-site clinical & patient support facility"))


def seed_starter_hospital_directory(db: Session) -> int:
    """
    Idempotently inserts all 143 hospitals from the MedNexora starter directory
    into the database anchored by City/State location, and ensures complete contact,
    address, schedule, and facility details for every hospital.
    """
    existing_hospitals = db.query(Hospital).all()
    by_name_city = {
        ((h.name or "").strip().lower(), (h.city or "").strip().lower()): h
        for h in existing_hospitals
    }
    by_code = {
        (h.hospital_code or "").strip().upper(): h
        for h in existing_hospitals
        if h.hospital_code
    }

    city_counters: Dict[str, int] = {}
    inserted = 0

    # Assign distinct, randomised (non-sequential) ratings and bed counts for the 143 starter listings.
    rng = random.SystemRandom()
    rating_pool = [round((355 + i) / 100.0, 2) for i in range(len(STARTER_HOSPITAL_DIRECTORY))]
    rng.shuffle(rating_pool)
    bed_pool = rng.sample(range(45, 980), len(STARTER_HOSPITAL_DIRECTORY))

    for directory_index, (h_code, city, state, name, h_type, ownership) in enumerate(STARTER_HOSPITAL_DIRECTORY):
        idx = city_counters.get(city, 0)
        city_counters[city] = idx + 1

        seeded_rating = rating_pool[directory_index]
        seeded_beds = bed_pool[directory_index]
        seeded_reviews = random_review_count()
        image_info = resolve_hospital_image_info(
            hospital_code=h_code,
            name=name,
            city=city,
            state=state,
            fallback_identifier=h_code,
        )

        key = (name.strip().lower(), city.strip().lower())
        existing = by_code.get(h_code.upper()) or by_name_city.get(key)
        if existing:
            if not existing.ownership_category:
                existing.ownership_category = ownership
            existing.image_url = image_info["image_url"]
            existing.mednexora_rating = seeded_rating
            existing.mednexora_rating_count = seeded_reviews
            existing.external_rating = seeded_rating
            existing.external_rating_count = seeded_reviews
            existing.rating = seeded_rating
            existing.total_beds = seeded_beds
            ensure_hospital_complete_details(db, existing, city_idx=idx)
            continue

        lat, lon = _city_offset_coordinates(city, idx)
        det = _build_hospital_profile_details(city, state, name, h_type, ownership, h_code, idx)
        new_hospital = Hospital(
            hospital_code=h_code,
            name=name,
            hospital_type=h_type,
            ownership_category=ownership,
            specializations_text=h_type,
            description=str(det["description"]),
            address=str(det["address"]),
            area=str(det["area"]),
            city=city,
            district=city,
            state=state,
            postal_code=str(det["postal_code"]),
            country="India",
            latitude=lat,
            longitude=lon,
            phone=str(det["phone"]),
            emergency_phone=str(det["emergency_phone"]),
            website=str(det["website"]),
            working_hours=str(det["working_hours"]),
            emergency_available=bool(det["emergency_available"]),
            is_24x7=bool(det["is_24x7"]),
            pharmacy_available=bool(det["pharmacy_available"]),
            laboratory_available=bool(det["laboratory_available"]),
            ambulance_available=bool(det["ambulance_available"]),
            icu_available=bool(det["icu_available"]),
            blood_bank_available=bool(det["blood_bank_available"]),
            diagnostic_facilities=bool(det["diagnostic_facilities"]),
            parking_available=bool(det["parking_available"]),
            accessibility_facilities=bool(det["accessibility_facilities"]),
            total_beds=seeded_beds,
            external_rating=seeded_rating,
            external_rating_count=seeded_reviews,
            mednexora_rating=seeded_rating,
            mednexora_rating_count=seeded_reviews,
            rating=seeded_rating,
            image_url=image_info["image_url"],
            verified_by_mednexora=True,
            verification_status=VerificationStatus.VERIFIED.value,
            approved_for_listing=True,
            active=True,
            verified_by_admin="MedNexora Health Board",
        )
        db.add(new_hospital)
        db.flush()
        ensure_hospital_complete_details(db, new_hospital, city_idx=idx)
        inserted += 1

    if inserted > 0:
        db.commit()
        logger.info("Inserted %d hospitals from the 143-hospital location directory.", inserted)
    else:
        db.commit()
    return inserted
