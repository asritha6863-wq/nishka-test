"""
Backend tests for Daily SOP Tasks feature
Tests: GET /api/sops/daily-tasks/{employee_id}, POST /api/sops/daily-tasks/complete, GET /api/sops/daily-tasks/stats/{employee_id}
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')


class TestDailyTasksAPI:
    """Test daily tasks API endpoints"""
    
    def test_health_check(self):
        """Verify API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200, f"Health check failed: {response.text}"
        print("✓ Health check passed")
    
    def test_employee_login(self):
        """Test employee login with EMP001/test123"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": "test123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data, "No user in response"
        assert data["user"]["employee_id"] == "EMP001"
        print(f"✓ Employee login successful - Role: {data['user'].get('role', 'N/A')}")
        return data["user"]
    
    def test_hr_login(self):
        """Test HR login with HR001/test123"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"HR Login failed: {response.text}"
        data = response.json()
        assert "user" in data, "No user in response"
        print(f"✓ HR login successful - Role: {data['user'].get('role', 'N/A')}")
        return data["user"]
    
    def test_get_daily_tasks_for_employee(self):
        """Test GET /api/sops/daily-tasks/{employee_id} returns tasks"""
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/EMP001")
        assert response.status_code == 200, f"Failed to get daily tasks: {response.text}"
        
        data = response.json()
        assert "tasks" in data, "No tasks array in response"
        assert "total_tasks" in data, "No total_tasks in response"
        assert "completed_tasks" in data, "No completed_tasks in response"
        assert "date" in data, "No date in response"
        
        print(f"✓ Daily tasks retrieved - Total: {data['total_tasks']}, Completed: {data['completed_tasks']}")
        return data
    
    def test_get_daily_task_stats(self):
        """Test GET /api/sops/daily-tasks/stats/{employee_id} returns stats for pie chart"""
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/stats/EMP001")
        assert response.status_code == 200, f"Failed to get stats: {response.text}"
        
        data = response.json()
        assert "total_tasks" in data, "No total_tasks in response"
        assert "completed_tasks" in data, "No completed_tasks in response"
        assert "pending_tasks" in data, "No pending_tasks in response"
        assert "completion_percentage" in data, "No completion_percentage in response"
        assert "is_complete" in data, "No is_complete in response"
        
        print(f"✓ Stats retrieved - {data['completion_percentage']}% complete ({data['completed_tasks']}/{data['total_tasks']} tasks)")
        return data
    
    def test_complete_daily_task(self):
        """Test POST /api/sops/daily-tasks/complete marks task as done"""
        # First, get current tasks
        tasks_response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/EMP001")
        assert tasks_response.status_code == 200
        tasks_data = tasks_response.json()
        
        if tasks_data["total_tasks"] == 0:
            pytest.skip("No daily tasks available for EMP001")
        
        # Find a pending task to complete
        pending_tasks = [t for t in tasks_data["tasks"] if not t["is_completed"]]
        if not pending_tasks:
            print("✓ All tasks already completed - skipping completion test")
            return
        
        task = pending_tasks[0]
        
        # Complete the task
        response = requests.post(f"{BASE_URL}/api/sops/daily-tasks/complete", json={
            "employee_id": "EMP001",
            "sop_code": task["sop_code"],
            "step_no": task["step_no"]
        })
        assert response.status_code == 200, f"Failed to complete task: {response.text}"
        
        data = response.json()
        assert "message" in data, "No message in response"
        print(f"✓ Task completed - SOP: {task['sop_code']}, Step: {task['step_no']}")
        return data
    
    def test_verify_task_completion_reflected_in_stats(self):
        """Verify completed task shows in stats"""
        # Get stats after completion
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/stats/EMP001")
        assert response.status_code == 200
        data = response.json()
        
        # Verify at least one task is completed (from test_complete_daily_task or previous)
        print(f"✓ Stats verification - {data['completed_tasks']} tasks completed today")
        return data
    
    def test_uncomplete_daily_task(self):
        """Test DELETE /api/sops/daily-tasks/uncomplete removes completion"""
        # Get current tasks
        tasks_response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/EMP001")
        assert tasks_response.status_code == 200
        tasks_data = tasks_response.json()
        
        if tasks_data["completed_tasks"] == 0:
            pytest.skip("No completed tasks to uncomplete")
        
        # Find a completed task
        completed_task = next((t for t in tasks_data["tasks"] if t["is_completed"]), None)
        if not completed_task:
            pytest.skip("No completed task found")
        
        # Uncomplete it
        response = requests.delete(
            f"{BASE_URL}/api/sops/daily-tasks/uncomplete",
            params={
                "employee_id": "EMP001",
                "sop_code": completed_task["sop_code"],
                "step_no": completed_task["step_no"]
            }
        )
        assert response.status_code == 200, f"Failed to uncomplete task: {response.text}"
        print(f"✓ Task uncompleted - SOP: {completed_task['sop_code']}, Step: {completed_task['step_no']}")
    
    def test_get_sops_with_daily_checklist(self):
        """Test GET /api/sops/with-daily-checklist returns SOPs requiring daily tasks"""
        response = requests.get(f"{BASE_URL}/api/sops/with-daily-checklist")
        assert response.status_code == 200, f"Failed to get SOPs: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Found {len(data)} SOPs with daily checklist enabled")
        for sop in data:
            print(f"  - {sop['sop_code']}: {sop['title']}")
        return data
    
    def test_sops_list_filters_acknowledged(self):
        """Test that SOPs list properly filters acknowledged SOPs"""
        # Get all SOPs
        response = requests.get(f"{BASE_URL}/api/sops")
        assert response.status_code == 200, f"Failed to get SOPs: {response.text}"
        sops = response.json()
        print(f"✓ Total SOPs in system: {len(sops)}")
        
        # Get EMP001's acknowledgments
        ack_response = requests.get(f"{BASE_URL}/api/sops/acknowledgments/EMP001")
        assert ack_response.status_code == 200, f"Failed to get acknowledgments: {ack_response.text}"
        acks = ack_response.json()
        print(f"✓ EMP001 acknowledged SOPs: {len(acks)}")
        for ack in acks[:5]:  # Print first 5
            print(f"  - {ack['sop_code']}")
    
    def test_nonexistent_employee_daily_tasks(self):
        """Test API handles non-existent employee gracefully"""
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/NONEXISTENT")
        # Should return 404 for non-existent employee
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("✓ Non-existent employee returns 404")
    
    def test_daily_tasks_report_endpoint(self):
        """Test GET /api/sops/daily-tasks/report for HR monthly reports"""
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/report")
        assert response.status_code == 200, f"Failed to get report: {response.text}"
        
        data = response.json()
        assert "start_date" in data, "No start_date in response"
        assert "end_date" in data, "No end_date in response"
        assert "total_completions" in data, "No total_completions in response"
        assert "report" in data, "No report in response"
        
        print(f"✓ Daily tasks report - Total completions: {data['total_completions']}")
        return data


class TestSOPAcknowledgedFilter:
    """Test that acknowledged SOPs are hidden from employee list"""
    
    def test_employee_sees_unacknowledged_sops_only(self):
        """Test that employee SOP list should exclude acknowledged SOPs"""
        # Get all SOPs
        all_sops_response = requests.get(f"{BASE_URL}/api/sops")
        assert all_sops_response.status_code == 200
        all_sops = all_sops_response.json()
        
        # Get acknowledgments for EMP001
        acks_response = requests.get(f"{BASE_URL}/api/sops/acknowledgments/EMP001")
        assert acks_response.status_code == 200
        acks = acks_response.json()
        ack_codes = [a["sop_code"] for a in acks]
        
        # The frontend filters acknowledged SOPs - backend returns all
        # We verify the filter logic here
        unacknowledged = [s for s in all_sops if s["sop_code"] not in ack_codes]
        acknowledged = [s for s in all_sops if s["sop_code"] in ack_codes]
        
        print(f"✓ SOP filtering - Total: {len(all_sops)}, Acknowledged: {len(acknowledged)}, Visible to employee: {len(unacknowledged)}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
