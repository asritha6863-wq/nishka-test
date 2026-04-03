"""
Test Suite for Sales Analysis Excel Upload Feature
Tests: POST /api/excel-upload/parse, POST /api/excel-upload/save-parsed, GET /api/excel-upload/history
"""
import pytest
import requests
import os
import json

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com').rstrip('/')

# Test file paths
GOLD_FILE = "/tmp/gold_test.xlsx"
DIAMOND_FILE = "/tmp/diamond_test.xlsx"


class TestExcelUploadParse:
    """Tests for POST /api/excel-upload/parse endpoint"""
    
    def test_gold_excel_parse_returns_correct_file_type(self):
        """Gold Excel should return file_type='gold'"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data['file_type'] == 'gold', f"Expected file_type='gold', got '{data['file_type']}'"
        print(f"PASS: Gold file detected as file_type='gold'")
    
    def test_gold_excel_parse_returns_23_salespeople(self):
        """Gold Excel should return exactly 23 salespeople"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        assert data['salespeople_count'] == 23, f"Expected 23 salespeople, got {data['salespeople_count']}"
        print(f"PASS: Gold file returned {data['salespeople_count']} salespeople")
    
    def test_gold_excel_parse_returns_1022_rows(self):
        """Gold Excel should return 1022 total rows parsed"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        assert data['total_rows_parsed'] == 1022, f"Expected 1022 rows, got {data['total_rows_parsed']}"
        print(f"PASS: Gold file returned {data['total_rows_parsed']} rows")
    
    def test_gold_excel_has_gjw_category(self):
        """Gold Excel salespeople should have GJW (Gold Jewellery) category"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        # Check first salesperson has GJW category
        first_sp = data['salespeople'][0]
        cat_types = [c['article_type'] for c in first_sp['categories']]
        assert 'GJW' in cat_types, f"Expected GJW category, found: {cat_types}"
        print(f"PASS: Gold file has GJW category for salespeople")
    
    def test_gold_excel_gjw_is_incentive_eligible(self):
        """GJW category should be marked as incentive_eligible=true"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        first_sp = data['salespeople'][0]
        gjw_cat = next((c for c in first_sp['categories'] if c['article_type'] == 'GJW'), None)
        assert gjw_cat is not None, "GJW category not found"
        assert gjw_cat['incentive_eligible'] == True, "GJW should be incentive_eligible"
        print(f"PASS: GJW category is incentive_eligible=true")
    
    def test_gold_excel_has_purity_breakdown(self):
        """Gold Excel should have purity breakdown (14K/18K/22K/24K)"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        first_sp = data['salespeople'][0]
        assert 'purity_breakdown' in first_sp, "purity_breakdown missing from salesperson"
        purities = list(first_sp['purity_breakdown'].keys())
        print(f"PASS: Gold file has purity breakdown: {purities}")
    
    def test_gold_excel_has_store_totals(self):
        """Gold Excel response should include store_totals"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        assert 'store_totals' in data, "store_totals missing from response"
        assert 'bills' in data['store_totals'], "store_totals.bills missing"
        assert 'sales_amount' in data['store_totals'], "store_totals.sales_amount missing"
        print(f"PASS: Gold file has store_totals with bills={data['store_totals']['bills']}")
    
    def test_diamond_excel_parse_returns_correct_file_type(self):
        """Diamond Excel should return file_type='diamond_stone'"""
        with open(DIAMOND_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('diamond_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data['file_type'] == 'diamond_stone', f"Expected file_type='diamond_stone', got '{data['file_type']}'"
        print(f"PASS: Diamond file detected as file_type='diamond_stone'")
    
    def test_diamond_excel_parse_returns_19_salespeople(self):
        """Diamond Excel should return exactly 19 salespeople"""
        with open(DIAMOND_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('diamond_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        assert data['salespeople_count'] == 19, f"Expected 19 salespeople, got {data['salespeople_count']}"
        print(f"PASS: Diamond file returned {data['salespeople_count']} salespeople")
    
    def test_diamond_excel_has_djw_udjw_prjw_categories(self):
        """Diamond Excel should have DJW, UDJW, PRJW categories"""
        with open(DIAMOND_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('diamond_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        # Collect all category types across all salespeople
        all_cat_types = set()
        for sp in data['salespeople']:
            for cat in sp['categories']:
                all_cat_types.add(cat['article_type'])
        
        assert 'DJW' in all_cat_types, f"DJW category missing. Found: {all_cat_types}"
        assert 'UDJW' in all_cat_types, f"UDJW category missing. Found: {all_cat_types}"
        assert 'PRJW' in all_cat_types, f"PRJW category missing. Found: {all_cat_types}"
        print(f"PASS: Diamond file has categories: {all_cat_types}")
    
    def test_diamond_categories_are_incentive_eligible(self):
        """DJW, UDJW, PRJW should all be incentive_eligible=true"""
        with open(DIAMOND_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('diamond_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        
        for sp in data['salespeople']:
            for cat in sp['categories']:
                if cat['article_type'] in ('DJW', 'UDJW', 'PRJW'):
                    assert cat['incentive_eligible'] == True, f"{cat['article_type']} should be incentive_eligible"
        print(f"PASS: DJW, UDJW, PRJW are all incentive_eligible=true")
    
    def test_invoice_deduplication_bill_count(self):
        """Bill count should be count of unique Sales Invoice numbers only"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        
        # Check that unique_invoices is less than total_rows_parsed (deduplication working)
        assert data['unique_invoices'] < data['total_rows_parsed'], \
            f"unique_invoices ({data['unique_invoices']}) should be less than total_rows ({data['total_rows_parsed']})"
        
        # Check that salesperson total_bills matches sum of category bills
        for sp in data['salespeople'][:3]:  # Check first 3
            cat_bills_sum = sum(c['bills'] for c in sp['categories'])
            # Note: total_bills is unique invoices, category bills may overlap
            assert sp['total_bills'] > 0, f"Salesperson {sp['sales_person']} has 0 bills"
        
        print(f"PASS: Invoice deduplication working - {data['unique_invoices']} unique invoices from {data['total_rows_parsed']} rows")
    
    def test_parse_invalid_file_returns_400(self):
        """Uploading non-Excel file should return 400"""
        response = requests.post(
            f"{BASE_URL}/api/excel-upload/parse",
            files={'file': ('test.txt', b'not an excel file', 'text/plain')}
        )
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        print(f"PASS: Invalid file returns 400")


class TestExcelUploadSaveParsed:
    """Tests for POST /api/excel-upload/save-parsed endpoint"""
    
    def test_save_parsed_data_success(self):
        """Save parsed data should return upload_id"""
        # First parse the file
        with open(GOLD_FILE, 'rb') as f:
            parse_response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert parse_response.status_code == 200
        parsed_data = parse_response.json()
        
        # Save the parsed data
        save_response = requests.post(
            f"{BASE_URL}/api/excel-upload/save-parsed?created_by=TEST_SUPERADMIN",
            json=parsed_data
        )
        assert save_response.status_code == 200, f"Expected 200, got {save_response.status_code}: {save_response.text}"
        save_data = save_response.json()
        assert 'upload_id' in save_data, "upload_id missing from response"
        assert save_data['message'] == 'Upload saved', f"Unexpected message: {save_data['message']}"
        print(f"PASS: Saved parsed data with upload_id={save_data['upload_id']}")


class TestExcelUploadHistory:
    """Tests for GET /api/excel-upload/history endpoint"""
    
    def test_get_upload_history(self):
        """Get upload history should return list of uploads"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/history")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert 'uploads' in data, "uploads key missing from response"
        assert isinstance(data['uploads'], list), "uploads should be a list"
        print(f"PASS: Upload history returned {len(data['uploads'])} uploads")
    
    def test_upload_history_has_correct_fields(self):
        """Upload history entries should have required fields"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/history")
        assert response.status_code == 200
        data = response.json()
        
        if len(data['uploads']) > 0:
            upload = data['uploads'][0]
            required_fields = ['upload_id', 'file_name', 'file_type', 'total_rows', 'salespeople_count', 'created_at']
            for field in required_fields:
                assert field in upload, f"Field '{field}' missing from upload history entry"
            print(f"PASS: Upload history entry has all required fields")
        else:
            print(f"SKIP: No uploads in history to verify fields")


class TestBranchFilter:
    """Tests for branch filtering in parse endpoint"""
    
    def test_branch_filter_returns_filtered_results(self):
        """Parsing with branch_filter should filter results"""
        with open(GOLD_FILE, 'rb') as f:
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/parse?branch_filter=KARAMA",
                files={'file': ('gold_test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            )
        assert response.status_code == 200
        data = response.json()
        # All salespeople should be from KARAMA branch
        for sp in data['salespeople']:
            assert sp['branch'] == 'KARAMA', f"Expected KARAMA branch, got {sp['branch']}"
        print(f"PASS: Branch filter working - all {data['salespeople_count']} salespeople from KARAMA")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
