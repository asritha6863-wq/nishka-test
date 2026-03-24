"""Score calculation helpers and AI summary generation."""
from typing import Dict, List, Optional
import uuid
import logging

from database import db, EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage

# Default score weights configuration
DEFAULT_SCORE_WEIGHTS = {
    "employee": {"self": 0.20, "reviewer_1": 0.30, "reviewer_2": 0.50},
    "manager": {"self": 0.20, "reviewer_1": 0.40, "reviewer_2": 0.40},
    "director": {"self": 0.20, "reviewer_1": 0.40, "reviewer_2": 0.40},
    "hod": {"self": 0.20, "reviewer_1": 0.40, "reviewer_2": 0.40},
}


async def get_score_weights() -> Dict:
    """Get score calculation weights from database or return defaults"""
    settings = await db.settings.find_one({"setting_type": "score_weights"})
    if settings:
        weights = settings.get("weights", {})
        for role in DEFAULT_SCORE_WEIGHTS:
            if role not in weights:
                weights[role] = DEFAULT_SCORE_WEIGHTS[role]
        return weights
    return DEFAULT_SCORE_WEIGHTS


async def calculate_weighted_final_score(
    self_score: float,
    reviewer_1_score: Optional[float],
    reviewer_2_score: Optional[float],
    employee_role: str
) -> float:
    weights = await get_score_weights()
    role_weights = weights.get(employee_role.lower(), DEFAULT_SCORE_WEIGHTS.get("employee"))
    
    total_weight = 0
    weighted_sum = 0
    
    if self_score is not None:
        weighted_sum += self_score * role_weights.get("self", 0.20)
        total_weight += role_weights.get("self", 0.20)
    
    if reviewer_1_score is not None:
        weighted_sum += reviewer_1_score * role_weights.get("reviewer_1", 0.30)
        total_weight += role_weights.get("reviewer_1", 0.30)
    
    if reviewer_2_score is not None:
        weighted_sum += reviewer_2_score * role_weights.get("reviewer_2", 0.50)
        total_weight += role_weights.get("reviewer_2", 0.50)
    
    if total_weight > 0:
        return round(weighted_sum / total_weight * (role_weights.get("self", 0.20) + role_weights.get("reviewer_1", 0.30) + role_weights.get("reviewer_2", 0.50)), 2)
    
    return self_score or 0


def calculate_advanced_score(question: Dict, target_value: float, achieved_value: float) -> Dict:
    if target_value == 0:
        return {"achievement_percentage": 0, "calculated_marks": 0, "explanation": "Target is zero"}
    
    achievement_percentage = (achieved_value / target_value) * 100
    max_marks = question.get("max_marks", 0)
    question_type = question.get("question_type", "")
    
    if question_type in ("sales_target", "gp_target"):
        cap_percentage = question.get("cap_percentage", 120.0)
        if achievement_percentage <= 100:
            marks_percentage = achievement_percentage
        else:
            marks_percentage = min(achievement_percentage, cap_percentage)
        calculated_marks = (marks_percentage / 100) * max_marks
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": f"Achieved {achievement_percentage:.1f}% (capped at {cap_percentage}%)"
        }
    elif question_type == "expense_target":
        optimal_min = question.get("optimal_min", 90.0)
        optimal_max = question.get("optimal_max", 100.0)
        overspend_max = question.get("overspend_max", 150.0)
        overspend_marks = question.get("overspend_marks_percentage", 75.0)
        spend_percentage = achievement_percentage
        
        if optimal_min <= spend_percentage <= optimal_max:
            marks_percentage = 100.0
            explanation = f"Optimal spend {spend_percentage:.1f}% (within {optimal_min}-{optimal_max}%)"
        elif spend_percentage > optimal_max:
            if spend_percentage <= overspend_max:
                marks_percentage = overspend_marks
                explanation = f"Overspend {spend_percentage:.1f}% (penalty applied: {overspend_marks}% marks)"
            else:
                marks_percentage = overspend_marks * 0.5
                explanation = f"Excessive overspend {spend_percentage:.1f}% (severe penalty)"
        else:
            marks_percentage = spend_percentage
            explanation = f"Underspend {spend_percentage:.1f}% (proportionate marks)"
        
        calculated_marks = (marks_percentage / 100) * max_marks
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": explanation
        }
    else:
        marks_percentage = min(achievement_percentage, 100)
        calculated_marks = (marks_percentage / 100) * max_marks
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": f"Achieved {achievement_percentage:.1f}%"
        }


async def generate_ai_summary(form_data: Dict, responses: list) -> str:
    """Generate AI summary for annual reports"""
    if not EMERGENT_AVAILABLE or LlmChat is None:
        return "AI summary is only available in Emergent environment."
    
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"annual_summary_{uuid.uuid4()}",
            system_message="You are an expert HR analyst for a jewelry retail company in UAE. Analyze employee performance data and provide comprehensive insights."
        ).with_model("openai", "gpt-5.2")
        
        prompt = f"""
Analyze the following performance data and provide a comprehensive summary:

Form: {form_data.get('title')}
Period: {form_data.get('form_type')}
Total Responses: {len(responses)}

Provide a brief analysis (2-3 paragraphs) covering:
1. Overall performance patterns
2. Key observations across the team
3. Recommendations for improvement
"""
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        return response
    except Exception as e:
        logging.error(f"Error generating AI summary: {str(e)}")
        return "AI summary unavailable at this time."
