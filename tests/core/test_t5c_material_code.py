import pytest

from apps.core.models import MaterialMaster, StandardReference
from apps.core.services.material import insert_material_code

pytestmark = pytest.mark.django_db


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
    )


class TestCodeInterval:
    def test_consecutive_codes_differ_by_11(self, std_ref):
        m1 = MaterialMaster(
            name="物资A",
            spec_model="spec1",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m1.save()
        m2 = MaterialMaster(
            name="物资B",
            spec_model="spec2",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m2.save()
        num1 = int(m1.material_code[1:])
        num2 = int(m2.material_code[1:])
        assert num2 - num1 == 11

    def test_first_code_format(self, std_ref):
        m = MaterialMaster(
            name="物资X",
            spec_model="specX",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m.save()
        assert m.material_code.startswith("M")
        assert len(m.material_code) == 9


class TestMigrationSequence:
    def test_sequence_after_existing_codes(self, std_ref):
        m1 = MaterialMaster(
            name="序列测试A",
            spec_model="seqA",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m1.save()
        m2 = MaterialMaster(
            name="序列测试B",
            spec_model="seqB",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m2.save()
        m3 = MaterialMaster(
            name="序列测试C",
            spec_model="seqC",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m3.save()
        num1 = int(m1.material_code[1:])
        num2 = int(m2.material_code[1:])
        num3 = int(m3.material_code[1:])
        assert num2 - num1 == 11
        assert num3 - num2 == 11

    def test_no_collision_after_multiple_creates(self, std_ref):
        codes = set()
        for i in range(10):
            m = MaterialMaster(
                name=f"碰撞测试{i}",
                spec_model=f"spec{i}",
                material_texture="20",
                standard_reference=std_ref,
                base_unit="kg",
            )
            m.save()
            assert m.material_code not in codes, f"编码 {m.material_code} 重复"
            codes.add(m.material_code)
        assert len(codes) == 10


class TestInsertMaterialCode:
    def test_insert_between_two_codes(self, std_ref):
        m1 = MaterialMaster(
            name="物资1",
            spec_model="specA",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m1.save()
        m2 = MaterialMaster(
            name="物资2",
            spec_model="specB",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m2.save()
        inserted_code = insert_material_code(m1)
        num1 = int(m1.material_code[1:])
        num2 = int(m2.material_code[1:])
        inserted_num = int(inserted_code[1:])
        assert num1 < inserted_num < num2

    def test_insert_after_last_code(self, std_ref):
        m = MaterialMaster(
            name="物资Last",
            spec_model="specL",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m.save()
        inserted_code = insert_material_code(m)
        assert inserted_code.startswith("M")
        m_num = int(m.material_code[1:])
        ins_num = int(inserted_code[1:])
        assert ins_num > m_num

    def test_insert_no_gap_falls_back(self, std_ref):
        m1 = MaterialMaster(
            name="物资G1",
            spec_model="specG1",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m1.save()
        m2 = MaterialMaster(
            name="物资G2",
            spec_model="specG2",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="kg",
        )
        m2.save()
        num1 = int(m1.material_code[1:])
        num2 = int(m2.material_code[1:])
        inserted_code = insert_material_code(m1)
        ins_num = int(inserted_code[1:])
        assert num1 < ins_num < num2
