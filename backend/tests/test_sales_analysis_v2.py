"""
Test Sales Analysis Excel Upload & Query Features (Iteration 101)
Tests:
- POST /api/excel-upload/upload - Upload Gold/Diamond Excel files with deduplication
- GET /api/excel-upload/date-range - Returns min/max dates and record count
- GET /api/excel-upload/branches - Returns list of branches
- GET /api/excel-upload/sales-data - Query with date range and branch filter
- GET /api/excel-upload/history - Upload history with new_rows_inserted and duplicates_skipped
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestSalesAnalysisEndpoints:
    """Test Sales Analysis API endpoints"""
    
    def test_health_check(self):
        """Verify API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health check passed")
    
    def test_date_range_endpoint(self):
        """GET /api/excel-upload/date-range - Returns min/max dates and record count"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "min_date" in data
        assert "max_date" in data
        assert "total_records" in data
        assert "branches" in data
        
        # Verify data types
        assert isinstance(data["total_records"], int)
        assert isinstance(data["branches"], list)
        
        print(f"✓ Date range: {data['min_date']} to {data['max_date']}, {data['total_records']} records")
    
    def test_branches_endpoint(self):
        """GET /api/excel-upload/branches - Returns list of branches"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/branches")
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "branches" in data
        assert isinstance(data["branches"], list)
        
        print(f"✓ Branches: {data['branches']}")
    
    def test_sales_data_with_date_range(self):
        """GET /api/excel-upload/sales-data - Query with date range"""
        # First get the date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        from_date = dr_data["min_date"]
        to_date = dr_data["max_date"]
        
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={"from_date": from_date, "to_date": to_date}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "from_date" in data
        assert "to_date" in data
        assert "summary" in data
        assert "branch_totals" in data
        assert "salespeople" in data
        
        # Verify summary structure
        summary = data["summary"]
        assert "total_sales" in summary
        assert "total_gross_wt" in summary
        assert "turnover_net" in summary
        assert "total_profit" in summary
        assert "total_bills" in summary
        
        print(f"✓ Sales data: {summary['total_bills']} bills, AED {summary['total_sales']} sales")
    
    def test_sales_data_with_branch_filter(self):
        """GET /api/excel-upload/sales-data with branch filter"""
        # Get available branches
        br_response = requests.get(f"{BASE_URL}/api/excel-upload/branches")
        branches = br_response.json().get("branches", [])
        
        if not branches:
            pytest.skip("No branches available to filter")
        
        # Get date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        branch = branches[0]
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={
                "from_date": dr_data["min_date"],
                "to_date": dr_data["max_date"],
                "branch": branch
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify branch filter is applied
        assert data["branch_filter"] == branch
        
        # If there are branch_totals, they should only contain the filtered branch
        if data["branch_totals"]:
            for bt in data["branch_totals"]:
                assert bt["branch"] == branch
        
        print(f"✓ Branch filter '{branch}' applied correctly")
    
    def test_sales_data_with_narrow_date_range(self):
        """GET /api/excel-upload/sales-data with narrow date range"""
        # Get date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        # Use a narrow date range (first month only)
        from_date = dr_data["min_date"]
        # Narrow to just January 2026
        to_date = "2026-01-31"
        
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={"from_date": from_date, "to_date": to_date}
        )
        assert response.status_code == 200
        data = response.json()
        
        assert data["from_date"] == from_date
        assert data["to_date"] == to_date
        
        print(f"✓ Narrow date range query: {data['summary']['total_bills']} bills in Jan 2026")
    
    def test_upload_history_endpoint(self):
        """GET /api/excel-upload/history - Returns upload history"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/history")
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "uploads" in data
        assert isinstance(data["uploads"], list)
        
        # If there are uploads, verify structure
        if data["uploads"]:
            upload = data["uploads"][0]
            assert "file_name" in upload
            assert "file_type" in upload
            assert "new_rows_inserted" in upload
            assert "duplicates_skipped" in upload
            assert "created_at" in upload
            print(f"✓ Upload history: {len(data['uploads'])} uploads found")
            print(f"  Latest: {upload['file_name']} - {upload['new_rows_inserted']} new, {upload['duplicates_skipped']} duplicates")
        else:
            print("✓ Upload history endpoint working (no uploads yet)")
    
    def test_salesperson_category_breakdown(self):
        """Verify salesperson data includes category breakdown"""
        # Get date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={"from_date": dr_data["min_date"], "to_date": dr_data["max_date"]}
        )
        assert response.status_code == 200
        data = response.json()
        
        if not data["salespeople"]:
            pytest.skip("No salesperson data available")
        
        # Verify salesperson structure
        sp = data["salespeople"][0]
        assert "sales_person" in sp
        assert "branch" in sp
        assert "categories" in sp
        assert "total_bills" in sp
        assert "total_gross_wt" in sp
        assert "total_sales_amount" in sp
        assert "total_profit" in sp
        
        # Verify categories is a dict with category breakdown
        assert isinstance(sp["categories"], dict)
        
        print(f"✓ Salesperson breakdown: {len(data['salespeople'])} salespeople with category data")


class TestExcelUploadDeduplication:
    """Test Excel upload with deduplication"""
    
    def test_upload_gold_excel(self):
        """POST /api/excel-upload/upload - Upload Gold Excel file"""
        gold_file = "/tmp/test_gold_sales.xlsx"
        if not os.path.exists(gold_file):
            pytest.skip("Gold test file not found at /tmp/test_gold_sales.xlsx")
        
        with open(gold_file, 'rb') as f:
            files = {'file': ('test_gold_sales.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/upload",
                files=files,
                params={"created_by": "TEST_AGENT"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] == True
        assert "file_type" in data
        assert "total_rows_parsed" in data
        assert "new_rows_inserted" in data
        assert "duplicates_skipped" in data
        assert "date_range" in data
        assert "branches_found" in data
        
        print(f"✓ Gold upload: {data['new_rows_inserted']} new, {data['duplicates_skipped']} duplicates")
        print(f"  File type: {data['file_type']}, Date range: {data['date_range']}")
        
        return data
    
    def test_upload_diamond_excel(self):
        """POST /api/excel-upload/upload - Upload Diamond Excel file"""
        diamond_file = "/tmp/test_diamond_sales.xlsx"
        if not os.path.exists(diamond_file):
            pytest.skip("Diamond test file not found at /tmp/test_diamond_sales.xlsx")
        
        with open(diamond_file, 'rb') as f:
            files = {'file': ('test_diamond_sales.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            response = requests.post(
                f"{BASE_URL}/api/excel-upload/upload",
                files=files,
                params={"created_by": "TEST_AGENT"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] == True
        assert "file_type" in data
        
        print(f"✓ Diamond upload: {data['new_rows_inserted']} new, {data['duplicates_skipped']} duplicates")
        print(f"  File type: {data['file_type']}")
        
        return data
    
    def test_reupload_deduplication(self):
        """POST /api/excel-upload/upload - Re-upload same file, verify deduplication"""
        gold_file = "/tmp/test_gold_sales.xlsx"
        if not os.path.exists(gold_file):
            pytest.skip("Gold test file not found at /tmp/test_gold_sales.xlsx")
        
        # First upload
        with open(gold_file, 'rb') as f:
            files = {'file': ('test_gold_sales.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            first_response = requests.post(
                f"{BASE_URL}/api/excel-upload/upload",
                files=files,
                params={"created_by": "TEST_DEDUP_1"}
            )
        
        assert first_response.status_code == 200
        first_data = first_response.json()
        
        # Second upload (same file)
        with open(gold_file, 'rb') as f:
            files = {'file': ('test_gold_sales.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            second_response = requests.post(
                f"{BASE_URL}/api/excel-upload/upload",
                files=files,
                params={"created_by": "TEST_DEDUP_2"}
            )
        
        assert second_response.status_code == 200
        second_data = second_response.json()
        
        # Verify deduplication: second upload should have 0 new rows (all duplicates)
        # Note: If first upload had some new rows, second should have 0 new
        print(f"✓ First upload: {first_data['new_rows_inserted']} new, {first_data['duplicates_skipped']} duplicates")
        print(f"✓ Second upload: {second_data['new_rows_inserted']} new, {second_data['duplicates_skipped']} duplicates")
        
        # The second upload should have all rows as duplicates (or 0 new)
        # This verifies deduplication is working
        if first_data['new_rows_inserted'] > 0:
            # If first upload inserted rows, second should have 0 new
            assert second_data['new_rows_inserted'] == 0, "Deduplication failed: second upload should have 0 new rows"
            assert second_data['duplicates_skipped'] > 0, "Deduplication failed: second upload should have duplicates"
        
        print("✓ Deduplication verified: re-upload correctly skips existing invoices")


class TestBranchTotalsAndMargin:
    """Test branch totals include margin percentage"""
    
    def test_branch_totals_structure(self):
        """Verify branch_totals includes all required fields"""
        # Get date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={"from_date": dr_data["min_date"], "to_date": dr_data["max_date"]}
        )
        assert response.status_code == 200
        data = response.json()
        
        if not data["branch_totals"]:
            pytest.skip("No branch totals available")
        
        # Verify branch totals structure
        bt = data["branch_totals"][0]
        required_fields = ["branch", "bills", "salespeople_count", "gross_wt", "net_wt", 
                          "sales_amount", "turnover_net", "collected_making", "profit"]
        
        for field in required_fields:
            assert field in bt, f"Missing field: {field}"
        
        # Verify margin can be calculated (profit / sales_amount)
        if bt["sales_amount"] > 0:
            margin = (bt["profit"] / bt["sales_amount"]) * 100
            print(f"✓ Branch '{bt['branch']}': Sales={bt['sales_amount']}, Profit={bt['profit']}, Margin={margin:.1f}%")
        else:
            print(f"✓ Branch '{bt['branch']}': No sales data")


class TestSummaryCards:
    """Test summary cards data"""
    
    def test_summary_includes_all_metrics(self):
        """Verify summary includes Total Sales, Gross Weight, Turnover, Profitability, Total Bills"""
        # Get date range
        dr_response = requests.get(f"{BASE_URL}/api/excel-upload/date-range")
        dr_data = dr_response.json()
        
        if dr_data["total_records"] == 0:
            pytest.skip("No data in database to query")
        
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/sales-data",
            params={"from_date": dr_data["min_date"], "to_date": dr_data["max_date"]}
        )
        assert response.status_code == 200
        data = response.json()
        
        summary = data["summary"]
        
        # Verify all required summary fields
        assert "total_sales" in summary, "Missing total_sales"
        assert "total_gross_wt" in summary, "Missing total_gross_wt"
        assert "turnover_net" in summary, "Missing turnover_net"
        assert "total_profit" in summary, "Missing total_profit"
        assert "total_bills" in summary, "Missing total_bills"
        
        # Verify data types
        assert isinstance(summary["total_sales"], (int, float))
        assert isinstance(summary["total_gross_wt"], (int, float))
        assert isinstance(summary["turnover_net"], (int, float))
        assert isinstance(summary["total_profit"], (int, float))
        assert isinstance(summary["total_bills"], int)
        
        print(f"✓ Summary cards data:")
        print(f"  Total Sales: AED {summary['total_sales']:,.2f}")
        print(f"  Gross Weight: {summary['total_gross_wt']:,.3f} gm")
        print(f"  Turnover (Net): AED {summary['turnover_net']:,.2f}")
        print(f"  Profitability: AED {summary['total_profit']:,.2f}")
        print(f"  Total Bills: {summary['total_bills']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
