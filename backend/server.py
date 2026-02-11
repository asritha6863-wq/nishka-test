from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from bson import ObjectId
import bcrypt
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Get LLM Key
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY')

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# ============ Pydantic Models ============

class PyObjectId(ObjectId):
    @classmethod
    def __get_validators__(cls):
        yield cls.validate
    
    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return ObjectId(v)
    
    @classmethod
    def __get_pydantic_json_schema__(cls, field_schema):
        field_schema.update(type="string")

# User Models
class UserCreate(BaseModel):
    employee_id: str
    name: str
    email: str
    password: str
    role: str  # "employee", "manager", "hr"
    department: Optional[str] = None
    manager_id: Optional[str] = None

class User(BaseModel):
    id: Optional[str] = None
    employee_id: str
    name: str
    email: str
    role: str
    department: Optional[str] = None
    manager_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class UserLogin(BaseModel):
    employee_id: str
    password: str

# Assessment Models
class QuantitativeMetrics(BaseModel):
    gold_jewellery_sales: float = 0  # out of 15
    studded_jewellery_sales: float = 0  # out of 15
    investment_scheme: float = 0  # out of 15
    converting_sales: float = 0  # out of 15
    after_sales_service: float = 0  # out of 10

class QualitativeMetrics(BaseModel):
    team_player: float = 0  # out of 10
    behavior: float = 0  # out of 10
    communication: float = 0  # out of 10

class AssessmentCreate(BaseModel):
    employee_id: str
    month: int  # 1-12
    year: int
    quantitative: QuantitativeMetrics
    qualitative: QualitativeMetrics
    employee_comments: Optional[str] = None

class Assessment(BaseModel):
    id: Optional[str] = None
    employee_id: str
    employee_name: Optional[str] = None
    month: int
    year: int
    quantitative: QuantitativeMetrics
    qualitative: QualitativeMetrics
    employee_comments: Optional[str] = None
    manager_comments: Optional[str] = None
    ai_insights: Optional[str] = None
    status: str = "draft"  # draft, submitted, approved, rejected
    total_score: float = 0
    quantitative_total: float = 0
    qualitative_total: float = 0
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    reviewed_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AssessmentUpdate(BaseModel):
    quantitative: Optional[QuantitativeMetrics] = None
    qualitative: Optional[QualitativeMetrics] = None
    employee_comments: Optional[str] = None

class AssessmentReview(BaseModel):
    status: str  # approved, rejected
    manager_comments: str

# Target Models
class Target(BaseModel):
    id: Optional[str] = None
    employee_id: str
    month: int
    year: int
    target_type: str  # gold, studded, investment, conversion, after_sales
    target_value: float
    created_at: datetime = Field(default_factory=datetime.utcnow)

class TargetCreate(BaseModel):
    employee_id: str
    month: int
    year: int
    target_type: str
    target_value: float

# ============ Helper Functions ============

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def calculate_score(assessment: Assessment) -> tuple:
    q_metrics = assessment.quantitative
    qual_metrics = assessment.qualitative
    
    quantitative_total = (
        q_metrics.gold_jewellery_sales +
        q_metrics.studded_jewellery_sales +
        q_metrics.investment_scheme +
        q_metrics.converting_sales +
        q_metrics.after_sales_service
    )
    
    qualitative_total = (
        qual_metrics.team_player +
        qual_metrics.behavior +
        qual_metrics.communication
    )
    
    total_score = quantitative_total + qualitative_total
    
    return total_score, quantitative_total, qualitative_total

async def generate_ai_insights(assessment: Assessment, user_name: str) -> str:
    """Generate AI insights for performance assessment"""
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"assessment_{assessment.employee_id}_{assessment.month}_{assessment.year}",
            system_message="You are an expert HR analyst for a jewelry retail company in UAE. Analyze employee performance data and provide concise, actionable insights for promotion and increment decisions."
        ).with_model("openai", "gpt-5.2")
        
        prompt = f"""
Employee: {user_name}
Month: {assessment.month}/{assessment.year}

QUANTITATIVE PERFORMANCE (out of 70):
- Gold Jewellery Sales: {assessment.quantitative.gold_jewellery_sales}/15
- Studded Jewellery Sales: {assessment.quantitative.studded_jewellery_sales}/15
- Investment Scheme: {assessment.quantitative.investment_scheme}/15
- Converting Sales: {assessment.quantitative.converting_sales}/15
- After Sales Service: {assessment.quantitative.after_sales_service}/10
Total Quantitative: {assessment.quantitative_total}/70

QUALITATIVE PERFORMANCE (out of 30):
- Team Player: {assessment.qualitative.team_player}/10
- Behavior: {assessment.qualitative.behavior}/10
- Communication: {assessment.qualitative.communication}/10
Total Qualitative: {assessment.qualitative_total}/30

Overall Score: {assessment.total_score}/100

Employee Comments: {assessment.employee_comments or 'None'}

Provide a brief analysis (2-3 paragraphs) covering:
1. Overall performance assessment
2. Key strengths and areas for improvement
3. Recommendation for promotion/increment eligibility
"""
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        return response
    except Exception as e:
        logging.error(f"Error generating AI insights: {str(e)}")
        return "AI insights unavailable at this time."

# ============ API Routes ============

# Auth Routes
@api_router.post("/login")
async def login(credentials: UserLogin):
    user = await db.users.find_one({"employee_id": credentials.employee_id})
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    user["id"] = str(user["_id"])
    user.pop("_id")
    user.pop("password")
    
    return {"user": user, "message": "Login successful"}

# User Routes (HR only)
@api_router.post("/users", response_model=User)
async def create_user(user_data: UserCreate):
    # Check if employee_id already exists
    existing_user = await db.users.find_one({"employee_id": user_data.employee_id})
    if existing_user:
        raise HTTPException(status_code=400, detail="Employee ID already exists")
    
    user_dict = user_data.dict()
    user_dict["password"] = hash_password(user_data.password)
    user_dict["created_at"] = datetime.utcnow()
    
    result = await db.users.insert_one(user_dict)
    user_dict["id"] = str(result.inserted_id)
    user_dict.pop("_id", None)
    user_dict.pop("password")
    
    return User(**user_dict)

@api_router.get("/users", response_model=List[User])
async def get_all_users():
    users = await db.users.find().to_list(1000)
    for user in users:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in users]

@api_router.get("/users/{employee_id}", response_model=User)
async def get_user(employee_id: str):
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user["id"] = str(user["_id"])
    user.pop("_id")
    user.pop("password", None)
    return User(**user)

@api_router.get("/users/manager/{manager_id}")
async def get_team_members(manager_id: str):
    """Get all employees under a specific manager"""
    team = await db.users.find({"manager_id": manager_id}).to_list(1000)
    for user in team:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in team]

# Assessment Routes
@api_router.post("/assessments", response_model=Assessment)
async def create_assessment(assessment_data: AssessmentCreate):
    # Check if assessment already exists for this month
    existing = await db.assessments.find_one({
        "employee_id": assessment_data.employee_id,
        "month": assessment_data.month,
        "year": assessment_data.year
    })
    if existing:
        raise HTTPException(status_code=400, detail="Assessment already exists for this month")
    
    # Get user name
    user = await db.users.find_one({"employee_id": assessment_data.employee_id})
    employee_name = user["name"] if user else "Unknown"
    
    assessment_dict = assessment_data.dict()
    assessment_dict["employee_name"] = employee_name
    assessment_dict["status"] = "draft"
    assessment_dict["created_at"] = datetime.utcnow()
    
    # Calculate scores
    assessment_obj = Assessment(**assessment_dict)
    total, quant, qual = calculate_score(assessment_obj)
    assessment_dict["total_score"] = total
    assessment_dict["quantitative_total"] = quant
    assessment_dict["qualitative_total"] = qual
    
    result = await db.assessments.insert_one(assessment_dict)
    assessment_dict["id"] = str(result.inserted_id)
    assessment_dict.pop("_id", None)
    
    return Assessment(**assessment_dict)

@api_router.get("/assessments/employee/{employee_id}")
async def get_employee_assessments(employee_id: str):
    """Get all assessments for an employee"""
    assessments = await db.assessments.find({"employee_id": employee_id}).sort("year", -1).sort("month", -1).to_list(1000)
    for assessment in assessments:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    return [Assessment(**assessment) for assessment in assessments]

@api_router.get("/assessments/manager/{manager_id}")
async def get_team_assessments(manager_id: str):
    """Get all assessments for a manager's team"""
    # Get team members
    team = await db.users.find({"manager_id": manager_id}).to_list(1000)
    employee_ids = [user["employee_id"] for user in team]
    
    # Get assessments for team
    assessments = await db.assessments.find({"employee_id": {"$in": employee_ids}}).sort("year", -1).sort("month", -1).to_list(1000)
    for assessment in assessments:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    return [Assessment(**assessment) for assessment in assessments]

@api_router.get("/assessments")
async def get_all_assessments():
    """Get all assessments (HR view)"""
    assessments = await db.assessments.find().sort("year", -1).sort("month", -1).to_list(1000)
    for assessment in assessments:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    return [Assessment(**assessment) for assessment in assessments]

@api_router.put("/assessments/{assessment_id}")
async def update_assessment(assessment_id: str, update_data: AssessmentUpdate):
    """Update assessment (employee only)"""
    assessment = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if assessment["status"] != "draft":
        raise HTTPException(status_code=400, detail="Can only update draft assessments")
    
    update_dict = {}
    if update_data.quantitative:
        update_dict["quantitative"] = update_data.quantitative.dict()
    if update_data.qualitative:
        update_dict["qualitative"] = update_data.qualitative.dict()
    if update_data.employee_comments is not None:
        update_dict["employee_comments"] = update_data.employee_comments
    
    # Recalculate scores
    if update_data.quantitative or update_data.qualitative:
        assessment_obj = Assessment(**assessment)
        if update_data.quantitative:
            assessment_obj.quantitative = update_data.quantitative
        if update_data.qualitative:
            assessment_obj.qualitative = update_data.qualitative
        
        total, quant, qual = calculate_score(assessment_obj)
        update_dict["total_score"] = total
        update_dict["quantitative_total"] = quant
        update_dict["qualitative_total"] = qual
    
    await db.assessments.update_one(
        {"_id": ObjectId(assessment_id)},
        {"$set": update_dict}
    )
    
    updated = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Assessment(**updated)

@api_router.post("/assessments/{assessment_id}/submit")
async def submit_assessment(assessment_id: str):
    """Submit assessment for manager review"""
    assessment = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if assessment["status"] != "draft":
        raise HTTPException(status_code=400, detail="Assessment already submitted")
    
    # Get user info for AI insights
    user = await db.users.find_one({"employee_id": assessment["employee_id"]})
    employee_name = user["name"] if user else "Unknown"
    
    # Generate AI insights
    assessment_obj = Assessment(**assessment)
    ai_insights = await generate_ai_insights(assessment_obj, employee_name)
    
    await db.assessments.update_one(
        {"_id": ObjectId(assessment_id)},
        {"$set": {
            "status": "submitted",
            "submitted_at": datetime.utcnow(),
            "ai_insights": ai_insights
        }}
    )
    
    updated = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Assessment(**updated)

@api_router.post("/assessments/{assessment_id}/review")
async def review_assessment(assessment_id: str, review_data: AssessmentReview, reviewer_id: str):
    """Manager reviews and approves/rejects assessment"""
    assessment = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if assessment["status"] != "submitted":
        raise HTTPException(status_code=400, detail="Assessment must be submitted before review")
    
    await db.assessments.update_one(
        {"_id": ObjectId(assessment_id)},
        {"$set": {
            "status": review_data.status,
            "manager_comments": review_data.manager_comments,
            "reviewed_at": datetime.utcnow(),
            "reviewed_by": reviewer_id
        }}
    )
    
    updated = await db.assessments.find_one({"_id": ObjectId(assessment_id)})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Assessment(**updated)

# Dashboard Routes
@api_router.get("/dashboard/employee/{employee_id}")
async def get_employee_dashboard(employee_id: str):
    """Get employee dashboard data"""
    assessments = await db.assessments.find({"employee_id": employee_id}).sort("year", -1).sort("month", -1).to_list(12)
    
    # Get current year assessments
    current_year = datetime.utcnow().year
    year_assessments = [a for a in assessments if a["year"] == current_year]
    
    # Calculate averages
    if year_assessments:
        avg_score = sum(a["total_score"] for a in year_assessments) / len(year_assessments)
        avg_quant = sum(a["quantitative_total"] for a in year_assessments) / len(year_assessments)
        avg_qual = sum(a["qualitative_total"] for a in year_assessments) / len(year_assessments)
    else:
        avg_score = 0
        avg_quant = 0
        avg_qual = 0
    
    for assessment in assessments:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    
    return {
        "recent_assessments": assessments[:6],
        "year_average": round(avg_score, 2),
        "quantitative_average": round(avg_quant, 2),
        "qualitative_average": round(avg_qual, 2),
        "total_assessments": len(year_assessments),
        "approved_count": len([a for a in year_assessments if a["status"] == "approved"])
    }

@api_router.get("/dashboard/manager/{manager_id}")
async def get_manager_dashboard(manager_id: str):
    """Get manager dashboard data"""
    # Get team members
    team = await db.users.find({"manager_id": manager_id}).to_list(1000)
    employee_ids = [user["employee_id"] for user in team]
    
    # Get pending assessments
    pending = await db.assessments.find({
        "employee_id": {"$in": employee_ids},
        "status": "submitted"
    }).to_list(1000)
    
    # Get all team assessments for current year
    current_year = datetime.utcnow().year
    all_assessments = await db.assessments.find({
        "employee_id": {"$in": employee_ids},
        "year": current_year
    }).to_list(1000)
    
    for assessment in pending:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    
    return {
        "team_size": len(team),
        "pending_reviews": len(pending),
        "pending_assessments": pending,
        "total_assessments": len(all_assessments),
        "approved_count": len([a for a in all_assessments if a["status"] == "approved"])
    }

@api_router.get("/dashboard/hr")
async def get_hr_dashboard():
    """Get HR dashboard data"""
    current_year = datetime.utcnow().year
    
    # Get all users
    all_users = await db.users.find().to_list(1000)
    
    # Get current year assessments
    assessments = await db.assessments.find({"year": current_year}).to_list(10000)
    
    # Calculate statistics
    total_employees = len([u for u in all_users if u["role"] == "employee"])
    total_managers = len([u for u in all_users if u["role"] == "manager"])
    
    approved = len([a for a in assessments if a["status"] == "approved"])
    pending = len([a for a in assessments if a["status"] == "submitted"])
    
    if assessments:
        avg_performance = sum(a["total_score"] for a in assessments) / len(assessments)
    else:
        avg_performance = 0
    
    return {
        "total_employees": total_employees,
        "total_managers": total_managers,
        "total_assessments": len(assessments),
        "approved_assessments": approved,
        "pending_reviews": pending,
        "average_performance": round(avg_performance, 2)
    }

# Reports Routes
@api_router.get("/reports/annual/{employee_id}")
async def get_annual_report(employee_id: str, year: int):
    """Get annual report for an employee"""
    assessments = await db.assessments.find({
        "employee_id": employee_id,
        "year": year,
        "status": "approved"
    }).sort("month", 1).to_list(12)
    
    if not assessments:
        return {"employee_id": employee_id, "year": year, "assessments": [], "annual_summary": None}
    
    # Calculate annual summary
    total_score = sum(a["total_score"] for a in assessments)
    avg_score = total_score / len(assessments)
    
    quant_total = sum(a["quantitative_total"] for a in assessments)
    avg_quant = quant_total / len(assessments)
    
    qual_total = sum(a["qualitative_total"] for a in assessments)
    avg_qual = qual_total / len(assessments)
    
    for assessment in assessments:
        assessment["id"] = str(assessment["_id"])
        assessment.pop("_id")
    
    return {
        "employee_id": employee_id,
        "year": year,
        "assessments": assessments,
        "annual_summary": {
            "total_assessments": len(assessments),
            "average_score": round(avg_score, 2),
            "average_quantitative": round(avg_quant, 2),
            "average_qualitative": round(avg_qual, 2),
            "performance_grade": "Excellent" if avg_score >= 85 else "Good" if avg_score >= 70 else "Average" if avg_score >= 50 else "Needs Improvement"
        }
    }

# Include the router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
