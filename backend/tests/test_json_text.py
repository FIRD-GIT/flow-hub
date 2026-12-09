from app.database import JSONText


def test_json_text_preserves_structured_values_and_legacy_strings():
    column_type = JSONText()
    value = ["macro context", {"source": "official"}]

    encoded = column_type.process_bind_param(value, None)

    assert column_type.process_result_value(encoded, None) == value
    assert column_type.process_result_value("legacy,plain,text", None) == "legacy,plain,text"
