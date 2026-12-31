import pytest

from apps.core.models import MaterialVariety
from apps.core.services.material import insert_variety_code

pytestmark = pytest.mark.django_db


class TestCodeInterval:
    def test_consecutive_codes_differ_by_11(self):
        v1 = MaterialVariety(name="物资A", spec_model="spec1", base_unit="kg")
        v1.save()
        v2 = MaterialVariety(name="物资B", spec_model="spec2", base_unit="kg")
        v2.save()
        num1 = int(v1.variety_code[1:])
        num2 = int(v2.variety_code[1:])
        assert num2 - num1 == 11

    def test_first_code_format(self):
        v = MaterialVariety(name="物资X", spec_model="specX", base_unit="kg")
        v.save()
        assert v.variety_code.startswith("M")
        assert len(v.variety_code) == 9


class TestMigrationSequence:
    def test_sequence_after_existing_codes(self):
        v1 = MaterialVariety(name="序列测试A", spec_model="seqA", base_unit="kg")
        v1.save()
        v2 = MaterialVariety(name="序列测试B", spec_model="seqB", base_unit="kg")
        v2.save()
        v3 = MaterialVariety(name="序列测试C", spec_model="seqC", base_unit="kg")
        v3.save()
        num1 = int(v1.variety_code[1:])
        num2 = int(v2.variety_code[1:])
        num3 = int(v3.variety_code[1:])
        assert num2 - num1 == 11
        assert num3 - num2 == 11

    def test_no_collision_after_multiple_creates(self):
        codes = set()
        for i in range(10):
            v = MaterialVariety(name=f"碰撞测试{i}", spec_model=f"spec{i}", base_unit="kg")
            v.save()
            assert v.variety_code not in codes, f"编码 {v.variety_code} 重复"
            codes.add(v.variety_code)
        assert len(codes) == 10


class TestInsertVarietyCode:
    def test_insert_between_two_codes(self):
        v1 = MaterialVariety(name="物资1", spec_model="specA", base_unit="kg")
        v1.save()
        v2 = MaterialVariety(name="物资2", spec_model="specB", base_unit="kg")
        v2.save()
        inserted_code = insert_variety_code(v1)
        num1 = int(v1.variety_code[1:])
        num2 = int(v2.variety_code[1:])
        inserted_num = int(inserted_code[1:])
        assert num1 < inserted_num < num2

    def test_insert_after_last_code(self):
        v = MaterialVariety(name="物资Last", spec_model="specL", base_unit="kg")
        v.save()
        inserted_code = insert_variety_code(v)
        assert inserted_code.startswith("M")
        v_num = int(v.variety_code[1:])
        ins_num = int(inserted_code[1:])
        assert ins_num > v_num

    def test_insert_no_gap_falls_back(self):
        v1 = MaterialVariety(name="物资G1", spec_model="specG1", base_unit="kg")
        v1.save()
        v2 = MaterialVariety(name="物资G2", spec_model="specG2", base_unit="kg")
        v2.save()
        num1 = int(v1.variety_code[1:])
        num2 = int(v2.variety_code[1:])
        inserted_code = insert_variety_code(v1)
        ins_num = int(inserted_code[1:])
        assert num1 < ins_num < num2
