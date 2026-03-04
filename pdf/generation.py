from __future__ import annotations

import random
import re
import string
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional

from faker import Faker


DATE_FMT = "%m/%d/%Y"
US_STATES = ["AL", "CA", "CO", "FL", "GA", "IL", "MA", "NC", "NJ", "NY", "PA", "TX", "VA", "WA"]
NAME_EXCLUDE_TOKENS = ("company", "user", "street")
FULL_NAME_TOKENS = ("fullname", "patientname", "insuredname")
PHONE_TOKENS = ("phone", "mobile", "cell", "tel")
DATE_TOKENS = ("dateofbirth", "birth", "dob")
GENERIC_DATE_TOKENS = ("today", "signed", "date")
ZIP_TOKENS = ("zip", "postal")
ID_TOKENS = ("member", "policy")
REMARK_TOKENS = ("remarks",)
REMARK_SUFFIXES = ("note", "comments", "description")


@dataclass
class Record:
    first_name: str
    last_name: str
    full_name: str
    address: str
    city: str
    state: str
    zip_code: str
    phone: str
    email: str
    dob: str
    today_date: str
    ssn: str
    ssn_last4: str
    claim_id: str
    reference_id: str
    member_id: str
    company: str
    note: str


@dataclass(frozen=True)
class FieldContext:
    name: str
    label: str
    label_norm: str
    occurrence: int
    max_length: int
    record: Record


@dataclass(frozen=True)
class RecordParts:
    ssn_first: str
    ssn_second: str
    ssn_last: str
    phone_first: str
    phone_second: str
    phone_last: str
    dob_month: str
    dob_day: str
    dob_year: str
    signed_month: str
    signed_day: str
    signed_year: str
    zip_first: str
    zip_last: str


def compute_handwritten_count(count: int, handwriting_percent: int) -> int:
    return round(count * handwriting_percent / 100)


def _faker(seed: Optional[int]) -> Faker:
    fake = Faker("en_US")
    if seed is not None:
        fake.seed_instance(seed)
    return fake


def generate_record(seed: Optional[int] = None) -> Record:
    fake = _faker(seed)
    rng = random.Random(seed)
    first_name = fake.first_name()
    last_name = fake.last_name()
    ssn_digits = "".join(rng.choice(string.digits) for _ in range(9))
    claim_id = f"CLM-{rng.randint(100000, 999999)}"
    reference_id = f"REF-{rng.randint(1000000, 9999999)}"
    member_id = f"ID{rng.randint(10000000, 99999999)}"
    return Record(
        first_name=first_name,
        last_name=last_name,
        full_name=f"{first_name} {last_name}",
        address=fake.street_address(),
        city=fake.city(),
        state=rng.choice(US_STATES),
        zip_code=fake.postcode(),
        phone=fake.numerify(text="(###) ###-####"),
        email=fake.email(),
        dob=fake.date_of_birth(minimum_age=21, maximum_age=80).strftime(DATE_FMT),
        today_date=datetime.utcnow().strftime(DATE_FMT),
        ssn=f"{ssn_digits[0:3]}-{ssn_digits[3:5]}-{ssn_digits[5:9]}",
        ssn_last4=ssn_digits[5:9],
        claim_id=claim_id,
        reference_id=reference_id,
        member_id=member_id,
        company=fake.company(),
        note="Verified by applicant",
    )


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _professional_placeholder(name: str) -> str:
    cleaned = re.sub(r"[_\-\s]+", " ", name).strip()
    if not cleaned:
        return "Provided"
    words = [part.capitalize() for part in cleaned.split()[:3]]
    return " ".join(words)


def _clip(value: str, max_length: int) -> str:
    if max_length > 0:
        return value[:max_length]
    return value


def _split_phone(phone: str) -> tuple[str, str, str]:
    digits = re.sub(r"\D", "", phone)
    digits = (digits + "0000000000")[:10]
    return digits[:3], digits[3:6], digits[6:10]


def _split_ssn(ssn: str) -> tuple[str, str, str]:
    digits = re.sub(r"\D", "", ssn)
    digits = (digits + "000000000")[:9]
    return digits[:3], digits[3:5], digits[5:9]


def _split_date(date_text: str) -> tuple[str, str, str]:
    month, day, year = date_text.split("/")
    return month, day, year


def _split_zip(zip_code: str) -> tuple[str, str]:
    digits = re.sub(r"\D", "", zip_code)
    if len(digits) >= 9:
        return digits[:5], digits[5:9]
    return digits[:5], ""


def _split_email(email: str, occurrence: int, max_length: int) -> str:
    if max_length <= 0:
        return email
    start = occurrence * max_length
    return email[start : start + max_length]


def _remarks_text(record: Record) -> str:
    return (
        f"I confirm the contact and mailing details for {record.full_name}. "
        f"Please contact {record.phone} if follow-up is needed."
    )


def _contains_any(text: str, tokens: tuple[str, ...]) -> bool:
    return any(token in text for token in tokens)


def _endswith_any(text: str, suffixes: tuple[str, ...]) -> bool:
    return any(text.endswith(suffix) for suffix in suffixes)


def _build_parts(record: Record) -> RecordParts:
    ssn_first, ssn_second, ssn_last = _split_ssn(record.ssn)
    phone_first, phone_second, phone_last = _split_phone(record.phone)
    dob_month, dob_day, dob_year = _split_date(record.dob)
    signed_month, signed_day, signed_year = _split_date(record.today_date)
    zip_first, zip_last = _split_zip(record.zip_code)
    return RecordParts(
        ssn_first=ssn_first,
        ssn_second=ssn_second,
        ssn_last=ssn_last,
        phone_first=phone_first,
        phone_second=phone_second,
        phone_last=phone_last,
        dob_month=dob_month,
        dob_day=dob_day,
        dob_year=dob_year,
        signed_month=signed_month,
        signed_day=signed_day,
        signed_year=signed_year,
        zip_first=zip_first,
        zip_last=zip_last,
    )


def _field_context(field_name: str, label: str, occurrence: int, max_length: int, record: Record) -> FieldContext:
    return FieldContext(
        name=field_name,
        label=label,
        label_norm=label.lower(),
        occurrence=occurrence,
        max_length=max_length,
        record=record,
    )


def _email_value(ctx: FieldContext, _: RecordParts) -> str:
    email_occurrence = ctx.occurrence
    if "line 2 of 2" in ctx.label_norm:
        email_occurrence = 1
    elif "line 1 of 2" in ctx.label_norm:
        email_occurrence = 0
    return _clip(_split_email(ctx.record.email, email_occurrence, ctx.max_length), ctx.max_length)


def _middle_initial(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.first_name[0], ctx.max_length)


def _first_name(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.first_name, ctx.max_length)


def _last_name(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.last_name, ctx.max_length)


def _full_name(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.full_name, ctx.max_length)


def _full_ssn(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.ssn, ctx.max_length)


def _full_phone(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.phone, ctx.max_length)


def _full_dob(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.dob, ctx.max_length)


def _today_date(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.today_date, ctx.max_length)


def _address(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.address, ctx.max_length)


def _apartment_unit(ctx: FieldContext, _: RecordParts) -> str:
    match = re.search(r"(Apt\.?|Unit)\s+([A-Za-z0-9-]+)", ctx.record.address)
    return _clip(match.group(2) if match else "", ctx.max_length)


def _city(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.city, ctx.max_length)


def _country(ctx: FieldContext, _: RecordParts) -> str:
    return _clip("US", ctx.max_length)


def _state(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.state, ctx.max_length)


def _zip(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.zip_code, ctx.max_length)


def _va_file_number(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(re.sub(r"\D", "", ctx.record.reference_id), ctx.max_length)


def _service_number(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(re.sub(r"\D", "", ctx.record.member_id), ctx.max_length)


def _claim_id(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.claim_id, ctx.max_length)


def _reference_id(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.reference_id, ctx.max_length)


def _member_id(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.member_id, ctx.max_length)


def _company(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(ctx.record.company, ctx.max_length)


def _remarks(ctx: FieldContext, _: RecordParts) -> str:
    if "continued" in ctx.label_norm:
        return ""
    return _clip(_remarks_text(ctx.record), ctx.max_length)


def _placeholder(ctx: FieldContext, _: RecordParts) -> str:
    return _clip(_professional_placeholder(ctx.label or ctx.name), ctx.max_length)


RuleFunc = Callable[[FieldContext, RecordParts], str]


FIELD_RULES: list[tuple[Callable[[FieldContext], bool], RuleFunc]] = [
    (lambda ctx: "email" in ctx.name, _email_value),
    (lambda ctx: "middleinitial" in ctx.name, _middle_initial),
    (lambda ctx: "firstname" in ctx.name or "beneficiaryfirstname" in ctx.name, _first_name),
    (lambda ctx: "lastname" in ctx.name, _last_name),
    (lambda ctx: _contains_any(ctx.name, FULL_NAME_TOKENS), _full_name),
    (
        lambda ctx: "name" in ctx.name and not _contains_any(ctx.name, NAME_EXCLUDE_TOKENS),
        _full_name,
    ),
    (lambda ctx: "socialsecuritynumberfirstthreenumbers" in ctx.name, lambda _ctx, parts: parts.ssn_first),
    (lambda ctx: "socialsecuritynumbersecondtwonumbers" in ctx.name, lambda _ctx, parts: parts.ssn_second),
    (
        lambda ctx: "socialsecuritynumberlastfournumbers" in ctx.name or "ssnlast4" in ctx.name,
        lambda _ctx, parts: parts.ssn_last,
    ),
    (lambda ctx: "socialsecurity" in ctx.name or ctx.name.endswith("ssn"), _full_ssn),
    (lambda ctx: "telephonenumberfirstthreenumbers" in ctx.name, lambda _ctx, parts: parts.phone_first),
    (lambda ctx: "telephonenumbersecondthreenumbers" in ctx.name, lambda _ctx, parts: parts.phone_second),
    (lambda ctx: "telephonenumberlastfournumbers" in ctx.name, lambda _ctx, parts: parts.phone_last),
    (lambda ctx: "internationalphonenumber" in ctx.name, lambda _ctx, _parts: ""),
    (lambda ctx: _contains_any(ctx.name, PHONE_TOKENS), _full_phone),
    (lambda ctx: "veteransdobmonth" in ctx.name or "dobmonth" in ctx.name, lambda _ctx, parts: parts.dob_month),
    (lambda ctx: "dobday" in ctx.name, lambda _ctx, parts: parts.dob_day),
    (lambda ctx: "dobyear" in ctx.name, lambda _ctx, parts: parts.dob_year),
    (lambda ctx: "datesignedmonth" in ctx.name, lambda _ctx, parts: parts.signed_month),
    (lambda ctx: "datesignedday" in ctx.name, lambda _ctx, parts: parts.signed_day),
    (lambda ctx: "datesignedyear" in ctx.name, lambda _ctx, parts: parts.signed_year),
    (lambda ctx: _contains_any(ctx.name, DATE_TOKENS), _full_dob),
    (lambda ctx: "signaturedate" in ctx.name, _today_date),
    (lambda ctx: _contains_any(ctx.name, GENERIC_DATE_TOKENS), _today_date),
    (lambda ctx: "mailingaddressnumberandstreet" in ctx.name or "street" in ctx.name, _address),
    (lambda ctx: "apartmentorunitnumber" in ctx.name, _apartment_unit),
    (lambda ctx: "mailingaddresscity" in ctx.name or ("city" in ctx.name and "capacity" not in ctx.name), _city),
    (lambda ctx: "country" in ctx.name, _country),
    (lambda ctx: "stateorprovince" in ctx.name or "state" in ctx.name, _state),
    (lambda ctx: "ziporpostalcodelastfournumbers" in ctx.name, lambda _ctx, parts: _clip(parts.zip_last, _ctx.max_length)),
    (lambda ctx: "ziporpostalcodefirstfivenumbers" in ctx.name, lambda _ctx, parts: _clip(parts.zip_first, _ctx.max_length)),
    (lambda ctx: _contains_any(ctx.name, ZIP_TOKENS), _zip),
    (lambda ctx: "vafilenumber" in ctx.name, _va_file_number),
    (lambda ctx: "servicenumber" in ctx.name, _service_number),
    (lambda ctx: "claim" in ctx.name, _claim_id),
    (lambda ctx: "reference" in ctx.name or ctx.name.endswith("ref"), _reference_id),
    (lambda ctx: _contains_any(ctx.name, ID_TOKENS) or (ctx.name.endswith("id") and "email" not in ctx.name), _member_id),
    (lambda ctx: "digitalsignature" in ctx.name, _full_name),
    (lambda ctx: "signature" in ctx.name, _full_name),
    (lambda ctx: "company" in ctx.name or "employer" in ctx.name, _company),
    (lambda ctx: _contains_any(ctx.name, REMARK_TOKENS) or _endswith_any(ctx.name, REMARK_SUFFIXES), _remarks),
]


def _field_value_from_parts(name: str, label: str, occurrence: int, max_length: int, record: Record) -> str:
    ctx = _field_context(name, label, occurrence, max_length, record)
    parts = _build_parts(record)
    for matcher, resolver in FIELD_RULES:
        if matcher(ctx):
            return resolver(ctx, parts)
    return _placeholder(ctx, parts)


def map_field_value(field_name: str, record: Record) -> str:
    return _field_value_from_parts(_norm(field_name), field_name, 0, 0, record)


def map_field_entry(field: dict[str, Any], record: Record) -> str:
    return _field_value_from_parts(
        _norm(str(field.get("name", ""))),
        str(field.get("label", "")),
        int(field.get("occurrence", 0)),
        int(field.get("max_length", 0)),
        record,
    )


def map_checkbox_entry(field: dict[str, Any]) -> bool:
    name = _norm(str(field.get("name", "")))
    label = str(field.get("label", "")).lower()

    if any(token in name for token in ["vreandefile", "edufile", "lgfile", "insurancefile"]):
        return False
    if "use only" in label or "revoked" in label:
        return False
    if any(token in name for token in ["drugabuse", "alcoholismoralcoholabuse", "infectionwiththehumanimmunodeficiencyvirushiv", "sicklecellanemia"]):
        return False
    if "except" in label or "limitation of consent" in label:
        return False
    if "authorize" in name or "authorize" in label or "consent" in label or "acknowledge" in label:
        return True
    if any(token in label for token in ["yes", "accept", "approve"]):
        return True
    if any(token in label for token in ["no", "decline", "opt out"]):
        return False
    return False
