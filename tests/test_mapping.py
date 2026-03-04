from pdf.generation import generate_record, map_field_entry, map_field_value


def test_mapping_common_fields() -> None:
    record = generate_record(seed=123)
    assert map_field_value("full_name", record) == record.full_name
    assert map_field_value("firstName", record) == record.first_name
    assert map_field_value("last_name", record) == record.last_name
    assert map_field_value("street_address", record) == record.address
    assert map_field_value("city", record) == record.city
    assert map_field_value("state", record) == record.state
    assert map_field_value("zip_code", record) == record.zip_code
    assert map_field_value("mobile_phone", record) == record.phone
    assert map_field_value("emailAddress", record) == record.email
    assert map_field_value("dateOfBirth", record) == record.dob
    assert map_field_value("signatureDate", record) == record.today_date
    assert map_field_value("ssn_last4", record) == record.ssn_last4
    assert map_field_value("reference_number", record) == record.reference_id


def test_mapping_unknown_field_uses_professional_placeholder() -> None:
    record = generate_record(seed=321)
    assert map_field_value("emergency_contact_notes", record) == "Emergency Contact Notes"


def test_mapping_segmented_email_uses_line_metadata() -> None:
    record = generate_record(seed=123)
    line1 = map_field_entry(
        {
            "name": "EMAIL_ADDRESS",
            "label": "7. E-MAIL ADDRESS (Optional). Line 1 of 2. 20 characters max.",
            "occurrence": 0,
            "max_length": 20,
        },
        record,
    )
    line2 = map_field_entry(
        {
            "name": "EMAIL_ADDRESS",
            "label": "7. E-MAIL ADDRESS (Optional). Line 2 of 2. 20 characters max.",
            "occurrence": 0,
            "max_length": 20,
        },
        record,
    )
    assert line1 != line2 or line2 == ""


def test_mapping_handles_compound_alias_field_names() -> None:
    record = generate_record(seed=456)
    assert map_field_value("phoneNumber_primary", record) == record.phone
    assert map_field_value("primaryPhone", record) == record.phone
    assert map_field_value("memberIdNumber", record) == record.member_id
