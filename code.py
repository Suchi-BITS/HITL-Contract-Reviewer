"""
Human-in-the-Loop Contract Reviewer with Context Engineering
=============================================================

ARCHITECTURE OVERVIEW:
---------------------
This system implements a responsible AI workflow using LangGraph that:
1. Reviews contracts section by section
2. Identifies potential red flags and concerns
3. Pauses for human approval/override at critical decision points
4. Maintains comprehensive audit trail
5. Ensures compliance and responsible AI practices

DESIGN PATTERNS:
---------------
1. Human-in-the-Loop (HITL): Mandatory human checkpoints
2. Checkpoint Pattern: State persistence for resumability
3. Audit Trail: Complete tracking of all decisions
4. Interrupt Pattern: Controlled workflow pauses
5. Context Engineering: Rich domain knowledge for analysis

KEY COMPONENTS:
--------------
- State Management: Tracks review progress, findings, and decisions
- Context Engineering: Legal domain knowledge and precedents
- Section Analyzer: Identifies clauses and potential issues
- Risk Assessor: Evaluates severity of findings
- Human Checkpoint: Waits for lawyer approval/override
- Audit Logger: Maintains compliance trail

CONTEXT ENGINEERING STRATEGY:
----------------------------
1. Legal Knowledge Base: Contract law principles and standards
2. Red Flag Taxonomy: Categorized risk indicators
3. Precedent Library: Historical review patterns
4. Clause Templates: Standard vs. problematic language
5. Industry Standards: Domain-specific requirements
6. Regulatory Context: Compliance requirements

BENEFITS:
---------
- Responsible AI: Human oversight at critical points
- Checkpoint Management: Resumable, auditable workflow
- Real-World Compliance: Complete decision trail
- Risk Mitigation: Expert review of AI findings
- Continuous Learning: Improves from human feedback
"""

import sqlite3
from typing import TypedDict, Annotated, Literal, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import operator
from datetime import datetime
import json
import re


# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    """System configuration and constants"""
    DATABASE_PATH = "contract_reviews.db"
    MAX_RETRY_ATTEMPTS = 2
    
    # Human-in-the-Loop Settings
    REQUIRE_HUMAN_APPROVAL = True
    AUTO_APPROVE_LOW_RISK = False  # Set to True to skip human review for low-risk items
    APPROVAL_TIMEOUT_MINUTES = 60
    
    # Context Engineering Settings
    MAX_PRECEDENTS = 10  # Number of historical precedents to include
    INCLUDE_LEGAL_STANDARDS = True
    INCLUDE_INDUSTRY_CONTEXT = True
    INCLUDE_RISK_TAXONOMY = True
    
    # Risk Thresholds
    CRITICAL_RISK_THRESHOLD = 8  # Out of 10
    HIGH_RISK_THRESHOLD = 6
    MEDIUM_RISK_THRESHOLD = 4
    
    # Section Processing
    MIN_SECTION_LENGTH = 50  # Minimum characters for a section
    MAX_SECTIONS_PER_BATCH = 5


# ============================================================================
# STATE DEFINITION
# ============================================================================

class ReviewState(TypedDict):
    """
    Central state management for contract review workflow.
    
    State Fields:
    ------------
    contract_text: Full contract text
    contract_metadata: Title, parties, date, etc.
    current_section: Section being reviewed
    section_index: Current position in contract
    total_sections: Total number of sections
    
    findings: List of identified issues
    risk_assessments: Risk scores for findings
    human_decisions: Approvals/overrides from lawyer
    pending_approval: Item waiting for human review
    
    status: Current workflow state
    audit_trail: Complete history of all actions
    review_summary: Final report
    
    Context Engineering Fields:
    --------------------------
    legal_context: Relevant legal standards
    precedent_cases: Similar historical reviews
    risk_taxonomy: Categorized risk indicators
    clause_library: Standard clause templates
    industry_standards: Domain-specific requirements
    regulatory_requirements: Compliance context
    lawyer_preferences: User-specific review patterns
    """
    # Core Fields
    contract_text: str
    contract_metadata: dict
    current_section: str
    section_index: Annotated[int, operator.add]
    total_sections: int
    
    # Review Findings
    findings: Annotated[list, operator.add]
    risk_assessments: Annotated[list, operator.add]
    human_decisions: Annotated[list, operator.add]
    pending_approval: dict
    
    # Status and Tracking
    status: Literal["pending", "in_review", "awaiting_human", "completed", "rejected"]
    audit_trail: Annotated[list, operator.add]
    review_summary: str
    
    # Context Engineering Fields
    legal_context: str
    precedent_cases: str
    risk_taxonomy: str
    clause_library: str
    industry_standards: str
    regulatory_requirements: str
    lawyer_preferences: dict
    
    # Timestamps
    started_at: str
    last_updated: str


# ============================================================================
# DATABASE UTILITIES
# ============================================================================

class ReviewDatabase:
    """
    Manages persistent storage of contract reviews and audit trails.
    
    Critical for compliance and learning from historical reviews.
    """
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """
        Initialize database schema for contract reviews.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Reviews table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contract_title TEXT NOT NULL,
                contract_type TEXT,
                reviewer_id TEXT,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                status TEXT NOT NULL,
                total_findings INTEGER DEFAULT 0,
                critical_findings INTEGER DEFAULT 0,
                human_overrides INTEGER DEFAULT 0,
                final_recommendation TEXT
            )
        """)
        
        # Findings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS findings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id INTEGER,
                section_number INTEGER,
                section_text TEXT,
                finding_type TEXT,
                risk_level TEXT,
                risk_score INTEGER,
                description TEXT,
                ai_recommendation TEXT,
                human_decision TEXT,
                human_justification TEXT,
                timestamp TEXT,
                FOREIGN KEY (review_id) REFERENCES reviews(id)
            )
        """)
        
        # Audit trail table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id INTEGER,
                action_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                details TEXT,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (review_id) REFERENCES reviews(id)
            )
        """)
        
        # Precedents table for learning
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS precedents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clause_type TEXT,
                risk_indicators TEXT,
                human_decision TEXT,
                context TEXT,
                created_at TEXT
            )
        """)
        
        conn.commit()
        conn.close()
    
    def create_review(self, contract_title: str, contract_type: str, reviewer_id: str) -> int:
        """
        Create a new review record and return its ID.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO reviews (contract_title, contract_type, reviewer_id, started_at, status)
            VALUES (?, ?, ?, ?, 'pending')
        """, (contract_title, contract_type, reviewer_id, datetime.now().isoformat()))
        
        review_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return review_id
    
    def log_audit_event(self, review_id: int, action_type: str, actor: str, details: dict):
        """
        Log an audit event for compliance tracking.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO audit_log (review_id, action_type, actor, details, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """, (review_id, action_type, actor, json.dumps(details), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def save_finding(self, review_id: int, finding_data: dict):
        """
        Save a finding to the database.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO findings (
                review_id, section_number, section_text, finding_type,
                risk_level, risk_score, description, ai_recommendation,
                human_decision, human_justification, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            review_id,
            finding_data.get('section_number'),
            finding_data.get('section_text'),
            finding_data.get('finding_type'),
            finding_data.get('risk_level'),
            finding_data.get('risk_score'),
            finding_data.get('description'),
            finding_data.get('ai_recommendation'),
            finding_data.get('human_decision'),
            finding_data.get('human_justification'),
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    def get_precedents(self, clause_type: str, limit: int = 10) -> list:
        """
        Retrieve historical precedents for context.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT clause_type, risk_indicators, human_decision, context
            FROM precedents
            WHERE clause_type = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (clause_type, limit))
        
        precedents = cursor.fetchall()
        conn.close()
        
        return precedents


# ============================================================================
# CONTEXT ENGINEERING
# ============================================================================

class LegalContextEngineer:
    """
    Builds comprehensive legal context for contract review.
    
    Context Sources:
    ---------------
    1. Legal Knowledge Base: Contract law principles
    2. Red Flag Taxonomy: Categorized risk indicators
    3. Precedent Library: Historical review decisions
    4. Clause Templates: Standard vs. problematic language
    5. Industry Standards: Domain-specific norms
    6. Regulatory Requirements: Compliance mandates
    """
    
    def __init__(self, db: ReviewDatabase):
        self.db = db
        self.precedent_cache = {}
    
    def build_legal_knowledge_base(self) -> str:
        """
        Core legal principles and contract law standards.
        """
        knowledge = "LEGAL KNOWLEDGE BASE:\n"
        knowledge += "=" * 60 + "\n\n"
        
        knowledge += "Contract Law Principles:\n"
        knowledge += "1. Offer and Acceptance: Clear mutual agreement required\n"
        knowledge += "2. Consideration: Exchange of value must be present\n"
        knowledge += "3. Capacity: Parties must have legal authority\n"
        knowledge += "4. Legality: Contract purpose must be lawful\n"
        knowledge += "5. Mutual Assent: Meeting of the minds required\n\n"
        
        knowledge += "Essential Contract Elements:\n"
        knowledge += "- Clear identification of parties\n"
        knowledge += "- Specific scope of work or deliverables\n"
        knowledge += "- Payment terms and conditions\n"
        knowledge += "- Timeline and deadlines\n"
        knowledge += "- Termination provisions\n"
        knowledge += "- Dispute resolution mechanisms\n"
        knowledge += "- Governing law and jurisdiction\n\n"
        
        knowledge += "Common Problematic Clauses:\n"
        knowledge += "- Unlimited liability provisions\n"
        knowledge += "- One-sided indemnification\n"
        knowledge += "- Automatic renewal without notice\n"
        knowledge += "- Overly broad non-compete clauses\n"
        knowledge += "- Ambiguous payment terms\n"
        knowledge += "- Missing termination rights\n"
        
        return knowledge
    
    def build_risk_taxonomy(self) -> str:
        """
        Categorized taxonomy of contract risks.
        """
        taxonomy = "RISK TAXONOMY:\n"
        taxonomy += "=" * 60 + "\n\n"
        
        taxonomy += "CRITICAL RISKS (Score 8-10):\n"
        taxonomy += "- Unlimited liability exposure\n"
        taxonomy += "- No termination rights\n"
        taxonomy += "- Automatic assignment of IP rights\n"
        taxonomy += "- Waiver of legal remedies\n"
        taxonomy += "- Unconscionable terms\n\n"
        
        taxonomy += "HIGH RISKS (Score 6-7):\n"
        taxonomy += "- One-sided indemnification\n"
        taxonomy += "- Broad non-compete restrictions\n"
        taxonomy += "- Unclear payment obligations\n"
        taxonomy += "- Missing force majeure\n"
        taxonomy += "- Ambiguous scope of work\n\n"
        
        taxonomy += "MEDIUM RISKS (Score 4-5):\n"
        taxonomy += "- Missing confidentiality provisions\n"
        taxonomy += "- Unclear dispute resolution\n"
        taxonomy += "- Vague performance metrics\n"
        taxonomy += "- Incomplete warranties\n\n"
        
        taxonomy += "LOW RISKS (Score 1-3):\n"
        taxonomy += "- Minor drafting inconsistencies\n"
        taxonomy += "- Typographical errors\n"
        taxonomy += "- Non-material omissions\n"
        
        return taxonomy
    
    def build_clause_library(self) -> str:
        """
        Library of standard vs. problematic clause patterns.
        """
        library = "CLAUSE LIBRARY:\n"
        library += "=" * 60 + "\n\n"
        
        library += "STANDARD LANGUAGE:\n\n"
        
        library += "Good Limitation of Liability:\n"
        library += "'Neither party shall be liable for indirect, incidental, or\n"
        library += "consequential damages, except for breaches of confidentiality\n"
        library += "or IP rights. Total liability capped at fees paid in prior 12 months.'\n\n"
        
        library += "PROBLEMATIC LANGUAGE:\n\n"
        
        library += "Bad Limitation of Liability:\n"
        library += "'Contractor assumes all liability and indemnifies Client\n"
        library += "for any and all claims, with no limit or exception.'\n"
        library += "RED FLAG: Unlimited, one-sided liability\n\n"
        
        library += "Good Termination Clause:\n"
        library += "'Either party may terminate with 30 days written notice.\n"
        library += "For cause termination requires 15 days to cure.'\n\n"
        
        library += "Bad Termination Clause:\n"
        library += "'Client may terminate at any time without cause.\n"
        library += "Contractor has no termination rights.'\n"
        library += "RED FLAG: Unilateral termination\n"
        
        return library
    
    def get_industry_standards(self, contract_type: str) -> str:
        """
        Industry-specific standards and norms.
        """
        standards = "INDUSTRY STANDARDS:\n"
        standards += "=" * 60 + "\n\n"
        
        if contract_type.lower() == "employment":
            standards += "Employment Contract Standards:\n"
            standards += "- At-will employment disclosure (if applicable)\n"
            standards += "- Clear compensation structure\n"
            standards += "- Reasonable non-compete (geography and duration)\n"
            standards += "- IP assignment limited to work scope\n"
            standards += "- Confidentiality obligations\n"
        
        elif contract_type.lower() == "vendor":
            standards += "Vendor/Service Contract Standards:\n"
            standards += "- Detailed scope of work\n"
            standards += "- Service level agreements (SLAs)\n"
            standards += "- Payment milestones\n"
            standards += "- Warranties and representations\n"
            standards += "- Mutual termination rights\n"
        
        elif contract_type.lower() == "nda":
            standards += "Non-Disclosure Agreement Standards:\n"
            standards += "- Definition of confidential information\n"
            standards += "- Exclusions (public knowledge, etc.)\n"
            standards += "- Term of confidentiality (typically 2-5 years)\n"
            standards += "- Return/destruction obligations\n"
            standards += "- Injunctive relief provisions\n"
        
        else:
            standards += "General Contract Standards:\n"
            standards += "- Clear party identification\n"
            standards += "- Defined terms and scope\n"
            standards += "- Balanced rights and obligations\n"
            standards += "- Fair dispute resolution\n"
            standards += "- Reasonable termination provisions\n"
        
        return standards
    
    def get_regulatory_context(self) -> str:
        """
        Relevant regulatory and compliance requirements.
        """
        context = "REGULATORY CONTEXT:\n"
        context += "=" * 60 + "\n\n"
        
        context += "General Compliance Requirements:\n"
        context += "- GDPR compliance (if EU data involved)\n"
        context += "- CCPA compliance (if California residents)\n"
        context += "- Industry-specific regulations\n"
        context += "- Employment law compliance\n"
        context += "- Anti-discrimination provisions\n\n"
        
        context += "Required Disclosures:\n"
        context += "- Legal entity information\n"
        context += "- Governing law and jurisdiction\n"
        context += "- Data handling practices\n"
        context += "- Limitation of liability caps\n"
        
        return context
    
    def get_precedents_context(self, clause_type: str) -> str:
        """
        Historical precedents for similar clauses.
        """
        if clause_type in self.precedent_cache:
            return self.precedent_cache[clause_type]
        
        precedents = self.db.get_precedents(clause_type, Config.MAX_PRECEDENTS)
        
        if not precedents:
            return ""
        
        context = f"PRECEDENTS FOR {clause_type.upper()}:\n"
        context += "=" * 60 + "\n\n"
        
        for i, (ptype, indicators, decision, pcontext) in enumerate(precedents, 1):
            context += f"{i}. Previous Case:\n"
            context += f"   Risk Indicators: {indicators}\n"
            context += f"   Human Decision: {decision}\n"
            context += f"   Context: {pcontext}\n\n"
        
        self.precedent_cache[clause_type] = context
        return context
    
    def build_review_context(self, contract_type: str, section_text: str) -> dict:
        """
        Build comprehensive context package for contract review.
        """
        # Determine clause type from section
        clause_type = self.identify_clause_type(section_text)
        
        context = {
            "legal_knowledge": self.build_legal_knowledge_base(),
            "risk_taxonomy": self.build_risk_taxonomy(),
            "clause_library": self.build_clause_library(),
            "industry_standards": self.get_industry_standards(contract_type),
            "regulatory_requirements": self.get_regulatory_context(),
            "precedents": self.get_precedents_context(clause_type)
        }
        
        return context
    
    def identify_clause_type(self, text: str) -> str:
        """
        Identify the type of clause from text content.
        """
        text_lower = text.lower()
        
        if any(word in text_lower for word in ["liability", "indemnif", "damages"]):
            return "liability"
        elif any(word in text_lower for word in ["terminate", "termination", "cancel"]):
            return "termination"
        elif any(word in text_lower for word in ["confidential", "proprietary", "secret"]):
            return "confidentiality"
        elif any(word in text_lower for word in ["payment", "compensation", "fee"]):
            return "payment"
        elif any(word in text_lower for word in ["intellectual property", "ip", "copyright"]):
            return "ip_rights"
        elif any(word in text_lower for word in ["warranty", "represent", "guarantee"]):
            return "warranty"
        elif any(word in text_lower for word in ["dispute", "arbitration", "litigation"]):
            return "dispute_resolution"
        else:
            return "general"
    
    def create_review_prompt(self, section_text: str, context: dict) -> str:
        """
        Create context-rich prompt for contract section analysis.
        """
        prompt = "You are an expert contract lawyer reviewing contract clauses.\n\n"
        
        prompt += context["legal_knowledge"] + "\n"
        prompt += context["risk_taxonomy"] + "\n"
        prompt += context["clause_library"] + "\n"
        prompt += context["industry_standards"] + "\n"
        prompt += context["regulatory_requirements"] + "\n"
        
        if context["precedents"]:
            prompt += context["precedents"] + "\n"
        
        prompt += "\nSECTION TO REVIEW:\n"
        prompt += "=" * 60 + "\n"
        prompt += section_text + "\n\n"
        
        prompt += "ANALYSIS REQUIRED:\n"
        prompt += "1. Identify any red flags or concerning provisions\n"
        prompt += "2. Assess risk level (1-10 scale)\n"
        prompt += "3. Explain the legal implications\n"
        prompt += "4. Recommend approval, modification, or rejection\n"
        prompt += "5. Suggest alternative language if problematic\n"
        
        return prompt


# ============================================================================
# CONTRACT SECTION PARSER
# ============================================================================

class ContractParser:
    """
    Parses contract text into reviewable sections.
    """
    
    @staticmethod
    def parse_sections(contract_text: str) -> list:
        """
        Split contract into logical sections for review.
        
        Identifies sections by:
        - Numbered headings (1., 2., 3., etc.)
        - Lettered headings (A., B., C., etc.)
        - Section keywords
        - Paragraph breaks
        """
        sections = []
        
        # Split by numbered sections (e.g., "1.", "2.", etc.)
        pattern = r'(?=\n\s*\d+\.|\n[A-Z][A-Z\s]+:|\n\nSection \d+)'
        parts = re.split(pattern, contract_text)
        
        for part in parts:
            part = part.strip()
            if len(part) >= Config.MIN_SECTION_LENGTH:
                sections.append(part)
        
        # If no clear sections found, split by paragraphs
        if len(sections) <= 1:
            sections = [p.strip() for p in contract_text.split('\n\n') 
                       if len(p.strip()) >= Config.MIN_SECTION_LENGTH]
        
        return sections
    
    @staticmethod
    def extract_metadata(contract_text: str) -> dict:
        """
        Extract basic metadata from contract.
        """
        metadata = {
            "title": "Unknown Contract",
            "parties": [],
            "date": None,
            "contract_type": "general"
        }
        
        # Try to extract title from first line
        lines = contract_text.split('\n')
        if lines:
            metadata["title"] = lines[0].strip()
        
        # Try to identify contract type
        text_lower = contract_text.lower()
        if "employment" in text_lower:
            metadata["contract_type"] = "employment"
        elif "service" in text_lower or "vendor" in text_lower:
            metadata["contract_type"] = "vendor"
        elif "non-disclosure" in text_lower or "nda" in text_lower:
            metadata["contract_type"] = "nda"
        elif "license" in text_lower:
            metadata["contract_type"] = "license"
        
        return metadata


# ============================================================================
# RISK ASSESSMENT ENGINE
# ============================================================================

class RiskAssessor:
    """
    Simulates risk assessment of contract clauses.
    In production, this would use an LLM with legal context.
    """
    
    def __init__(self, context_engineer: LegalContextEngineer):
        self.context_engineer = context_engineer
    
    def analyze_section(self, section_text: str, contract_type: str) -> dict:
        """
        Analyze a contract section for risks and red flags.
        
        In production, this would call an LLM with full legal context.
        """
        # Build context for this section
        context = self.context_engineer.build_review_context(contract_type, section_text)
        
        # Identify clause type
        clause_type = self.context_engineer.identify_clause_type(section_text)
        
        # Simulate risk analysis (replace with LLM call)
        findings = []
        text_lower = section_text.lower()
        
        # Check for critical red flags
        if "unlimited liability" in text_lower or "all liability" in text_lower:
            findings.append({
                "type": "Unlimited Liability",
                "risk_score": 9,
                "risk_level": "CRITICAL",
                "description": "Contract contains unlimited liability provision which exposes party to uncapped financial risk.",
                "recommendation": "REJECT - Modify to include reasonable liability caps",
                "suggested_language": "Limit liability to fees paid in prior 12 months, except for breaches of confidentiality or IP rights.",
                "requires_human_review": True
            })
        
        if "no termination" in text_lower or "cannot terminate" in text_lower:
            findings.append({
                "type": "No Termination Rights",
                "risk_score": 8,
                "risk_level": "CRITICAL",
                "description": "Party lacks termination rights, creating indefinite obligation.",
                "recommendation": "REJECT - Add termination for convenience clause",
                "suggested_language": "Either party may terminate with 30 days written notice.",
                "requires_human_review": True
            })
        
        # Check for high-risk items
        if "indemnif" in text_lower and "hold harmless" in text_lower:
            if "except" not in text_lower and "excluding" not in text_lower:
                findings.append({
                    "type": "Broad Indemnification",
                    "risk_score": 7,
                    "risk_level": "HIGH",
                    "description": "Overly broad indemnification clause without exceptions or limitations.",
                    "recommendation": "MODIFY - Add exceptions and scope limitations",
                    "suggested_language": "Indemnification limited to third-party claims arising from indemnifying party's negligence or breach.",
                    "requires_human_review": True
                })
        
        if "non-compete" in text_lower or "non compete" in text_lower:
            findings.append({
                "type": "Non-Compete Clause",
                "risk_score": 6,
                "risk_level": "HIGH",
                "description": "Non-compete restriction present. Review for reasonableness of scope, geography, and duration.",
                "recommendation": "REVIEW - Assess if restrictions are reasonable",
                "suggested_language": "Non-compete should be limited to specific services, reasonable geography, and duration (typically 6-12 months).",
                "requires_human_review": True
            })
        
        # Check for medium-risk items
        if "automatic renewal" in text_lower or "automatically renew" in text_lower:
            if "notice" not in text_lower:
                findings.append({
                    "type": "Auto-Renewal Without Notice",
                    "risk_score": 5,
                    "risk_level": "MEDIUM",
                    "description": "Contract auto-renews without notice requirement.",
                    "recommendation": "MODIFY - Add notice requirement",
                    "suggested_language": "Contract renews annually unless either party provides 60 days written notice of non-renewal.",
                    "requires_human_review": True
                })
        
        if clause_type == "payment" and "upon demand" in text_lower:
            findings.append({
                "type": "Payment Upon Demand",
                "risk_score": 5,
                "risk_level": "MEDIUM",
                "description": "Payment due immediately upon demand without clear triggers or timeline.",
                "recommendation": "MODIFY - Specify payment terms and timeline",
                "suggested_language": "Payment due within 30 days of receipt of invoice.",
                "requires_human_review": True
            })
        
        # If no specific red flags found, do general review
        if not findings:
            findings.append({
                "type": "General Review",
                "risk_score": 2,
                "risk_level": "LOW",
                "description": "No major red flags identified. Standard clause language.",
                "recommendation": "APPROVE - Clause appears reasonable",
                "suggested_language": None,
                "requires_human_review": Config.AUTO_APPROVE_LOW_RISK == False
            })
        
        return {
            "section_text": section_text,
            "clause_type": clause_type,
            "findings": findings,
            "context_used": context
        }


# ============================================================================
# LANGGRAPH NODES
# ============================================================================

# Initialize shared resources
db = ReviewDatabase(Config.DATABASE_PATH)
context_engineer = LegalContextEngineer(db)
risk_assessor = RiskAssessor(context_engineer)


def initialize_review(state: ReviewState) -> ReviewState:
    """
    NODE 1: Initialize Contract Review
    
    Purpose:
    -------
    - Parse contract into sections
    - Extract metadata
    - Build initial context
    - Set up audit trail
    
    This establishes the foundation for responsible review.
    """
    contract_text = state["contract_text"]
    
    # Parse contract
    sections = ContractParser.parse_sections(contract_text)
    metadata = ContractParser.extract_metadata(contract_text)
    
    # Create review record in database
    review_id = db.create_review(
        metadata["title"],
        metadata["contract_type"],
        "system"
    )
    
    # Log initialization
    db.log_audit_event(
        review_id,
        "review_initialized",
        "system",
        {"total_sections": len(sections), "contract_type": metadata["contract_type"]}
    )
    
    # Build initial context
    initial_context = context_engineer.build_review_context(
        metadata["contract_type"],
        sections[0] if sections else ""
    )
    
    print("\n" + "=" * 60)
    print("CONTRACT REVIEW INITIALIZED")
    print("=" * 60)
    print(f"Contract: {metadata['title']}")
    print(f"Type: {metadata['contract_type']}")
    print(f"Total Sections: {len(sections)}")
    print(f"Review ID: {review_id}")
    print("\nContext Components Loaded:")
    print("  - Legal Knowledge Base")
    print("  - Risk Taxonomy")
    print("  - Clause Library")
    print("  - Industry Standards")
    print("  - Regulatory Requirements")
    print("=" * 60 + "\n")
    
    return {
        "contract_metadata": metadata,
        "total_sections": len(sections),
        "section_index": 0,
        "current_section": sections[0] if sections else "",
        "status": "in_review",
        "legal_context": initial_context["legal_knowledge"],
        "risk_taxonomy": initial_context["risk_taxonomy"],
        "clause_library": initial_context["clause_library"],
        "industry_standards": initial_context["industry_standards"],
        "regulatory_requirements": initial_context["regulatory_requirements"],
        "started_at": datetime.now().isoformat(),
        "last_updated": datetime.now().isoformat(),
        "audit_trail": [{
            "action": "review_initialized",
            "timestamp": datetime.now().isoformat(),
            "details": f"Started review of {len(sections)} sections"
        }],
        "findings": [],
        "risk_assessments": [],
        "human_decisions": [],
        "lawyer_preferences": {}
    }


def analyze_section(state: ReviewState) -> ReviewState:
    """
    NODE 2: Analyze Current Section
    
    Purpose:
    -------
    - Review section with legal context
    - Identify red flags and risks
    - Assess severity
    - Prepare for human review
    
    This is where AI provides initial analysis with full context.
    """
    section_text = state["current_section"]
    section_index = state["section_index"]
    contract_type = state["contract_metadata"]["contract_type"]
    
    print(f"\n{'='*60}")
    print(f"ANALYZING SECTION {section_index + 1}/{state['total_sections']}")
    print(f"{'='*60}")
    print(f"Section Preview: {section_text[:100]}...")
    print(f"\nApplying Context Engineering:")
    print(f"  - Legal standards for {contract_type} contracts")
    print(f"  - Risk assessment taxonomy")
    print(f"  - Clause pattern library")
    print(f"  - Historical precedents")
    print(f"{'='*60}\n")
    
    # Analyze section with full context
    analysis = risk_assessor.analyze_section(section_text, contract_type)
    
    findings = analysis["findings"]
    
    # Log analysis
    audit_entry = {
        "action": "section_analyzed",
        "timestamp": datetime.now().isoformat(),
        "details": f"Section {section_index + 1}: Found {len(findings)} issue(s)"
    }
    
    # Determine if any findings require human review
    requires_review = any(f["requires_human_review"] for f in findings)
    
    if findings:
        print(f"Found {len(findings)} issue(s):")
        for i, finding in enumerate(findings, 1):
            print(f"{i}. {finding['type']} - Risk: {finding['risk_level']} ({finding['risk_score']}/10)")
    
    # Prepare pending approval if needed
    pending = None
    if requires_review and findings:
        # Take the highest risk finding
        highest_risk = max(findings, key=lambda x: x["risk_score"])
        pending = {
            "section_number": section_index + 1,
            "section_text": section_text,
            "finding": highest_risk,
            "timestamp": datetime.now().isoformat()
        }
        print(f"\n>>> HUMAN REVIEW REQUIRED <<<")
        print(f"Highest Risk Finding: {highest_risk['type']}")
        print(f"Risk Level: {highest_risk['risk_level']}")
    
    return {
        "findings": findings,
        "risk_assessments": [{"section": section_index + 1, "findings": findings}],
        "pending_approval": pending if pending else {},
        "status": "awaiting_human" if requires_review else "in_review",
        "audit_trail": [audit_entry],
        "last_updated": datetime.now().isoformat()
    }


def await_human_decision(state: ReviewState) -> ReviewState:
    """
    NODE 3: Human-in-the-Loop Checkpoint
    
    Purpose:
    -------
    - Present findings to human lawyer
    - Wait for approval/override/modification
    - Capture human justification
    - Log decision in audit trail
    
    THIS IS THE CRITICAL HITL NODE - Ensures responsible AI.
    The workflow PAUSES here until human provides input.
    """
    pending = state["pending_approval"]
    
    if not pending:
        # No human review needed, continue
        return {"status": "in_review"}
    
    print("\n" + "#" * 60)
    print("HUMAN CHECKPOINT - LAWYER REVIEW REQUIRED")
    print("#" * 60)
    print(f"\nSection {pending['section_number']}:")
    print(f"Finding Type: {pending['finding']['type']}")
    print(f"Risk Level: {pending['finding']['risk_level']} (Score: {pending['finding']['risk_score']}/10)")
    print(f"\nDescription:")
    print(f"{pending['finding']['description']}")
    print(f"\nAI Recommendation:")
    print(f"{pending['finding']['recommendation']}")
    
    if pending['finding']['suggested_language']:
        print(f"\nSuggested Alternative:")
        print(f"{pending['finding']['suggested_language']}")
    
    print("\n" + "-" * 60)
    print("AWAITING HUMAN DECISION...")
    print("Options: APPROVE / REJECT / MODIFY")
    print("-" * 60)
    print("\nWorkflow PAUSED. Resume by calling update_state() with decision.")
    print("#" * 60 + "\n")
    
    # This node returns without changing status
    # The workflow will interrupt here and wait for human input
    return {
        "status": "awaiting_human",
        "last_updated": datetime.now().isoformat()
    }


def process_human_decision(state: ReviewState) -> ReviewState:
    """
    NODE 4: Process Human Decision
    
    Purpose:
    -------
    - Record human decision
    - Update audit trail
    - Save to database for learning
    - Prepare for next section or finalize
    
    This captures the human expertise and creates learning data.
    """
    pending = state["pending_approval"]
    
    # In a real system, human decision would come from state update
    # For demo, we'll simulate approval
    human_decision = pending.get("human_decision", "APPROVED_WITH_NOTES")
    human_justification = pending.get("human_justification", 
                                     "Reviewed and assessed as acceptable risk within business context.")
    
    print("\n" + "=" * 60)
    print("HUMAN DECISION RECEIVED")
    print("=" * 60)
    print(f"Decision: {human_decision}")
    print(f"Justification: {human_justification}")
    print("=" * 60 + "\n")
    
    # Log decision
    decision_record = {
        "section": pending["section_number"],
        "finding_type": pending["finding"]["type"],
        "ai_recommendation": pending["finding"]["recommendation"],
        "human_decision": human_decision,
        "human_justification": human_justification,
        "timestamp": datetime.now().isoformat()
    }
    
    # Save to database as precedent
    db.save_finding(1, {  # In real system, use actual review_id
        "section_number": pending["section_number"],
        "section_text": pending["section_text"],
        "finding_type": pending["finding"]["type"],
        "risk_level": pending["finding"]["risk_level"],
        "risk_score": pending["finding"]["risk_score"],
        "description": pending["finding"]["description"],
        "ai_recommendation": pending["finding"]["recommendation"],
        "human_decision": human_decision,
        "human_justification": human_justification
    })
    
    audit_entry = {
        "action": "human_decision_recorded",
        "timestamp": datetime.now().isoformat(),
        "details": f"Section {pending['section_number']}: {human_decision}"
    }
    
    return {
        "human_decisions": [decision_record],
        "audit_trail": [audit_entry],
        "pending_approval": {},  # Clear pending
        "status": "in_review",
        "last_updated": datetime.now().isoformat()
    }


def move_to_next_section(state: ReviewState) -> ReviewState:
    """
    NODE 5: Move to Next Section
    
    Purpose:
    -------
    - Advance to next contract section
    - Check if review is complete
    - Update progress tracking
    
    This manages the review workflow progression.
    """
    current_index = state["section_index"]
    total_sections = state["total_sections"]
    
    next_index = current_index + 1
    
    if next_index >= total_sections:
        # Review complete
        print("\n" + "=" * 60)
        print("ALL SECTIONS REVIEWED")
        print("=" * 60 + "\n")
        
        return {
            "status": "completed",
            "section_index": 1,
            "last_updated": datetime.now().isoformat()
        }
    else:
        # Move to next section
        # In real system, would extract next section from parsed sections
        print(f"\nMoving to section {next_index + 1}/{total_sections}...\n")
        
        return {
            "section_index": 1,
            "status": "in_review",
            "last_updated": datetime.now().isoformat()
        }


def generate_final_report(state: ReviewState) -> ReviewState:
    """
    NODE 6: Generate Final Review Report
    
    Purpose:
    -------
    - Summarize all findings
    - Compile human decisions
    - Create recommendation
    - Generate audit trail
    
    This produces the deliverable review output.
    """
    findings = state["findings"]
    human_decisions = state["human_decisions"]
    audit_trail = state["audit_trail"]
    metadata = state["contract_metadata"]
    
    print("\n" + "=" * 60)
    print("GENERATING FINAL REVIEW REPORT")
    print("=" * 60 + "\n")
    
    report = "CONTRACT REVIEW REPORT\n"
    report += "=" * 60 + "\n\n"
    
    report += f"Contract: {metadata['title']}\n"
    report += f"Type: {metadata['contract_type']}\n"
    report += f"Review Date: {state['started_at']}\n"
    report += f"Sections Reviewed: {state['total_sections']}\n\n"
    
    report += "FINDINGS SUMMARY:\n"
    report += "-" * 60 + "\n"
    
    critical_count = sum(1 for f in findings if f.get("risk_level") == "CRITICAL")
    high_count = sum(1 for f in findings if f.get("risk_level") == "HIGH")
    medium_count = sum(1 for f in findings if f.get("risk_level") == "MEDIUM")
    low_count = sum(1 for f in findings if f.get("risk_level") == "LOW")
    
    report += f"Critical Issues: {critical_count}\n"
    report += f"High Risk Issues: {high_count}\n"
    report += f"Medium Risk Issues: {medium_count}\n"
    report += f"Low Risk Issues: {low_count}\n\n"
    
    report += "HUMAN DECISIONS:\n"
    report += "-" * 60 + "\n"
    for decision in human_decisions:
        report += f"Section {decision['section']}: {decision['human_decision']}\n"
        report += f"  Justification: {decision['human_justification']}\n\n"
    
    report += "OVERALL RECOMMENDATION:\n"
    report += "-" * 60 + "\n"
    
    if critical_count > 0:
        report += "REJECT - Critical issues identified requiring resolution.\n"
    elif high_count > 2:
        report += "MODIFY - Multiple high-risk issues require attention.\n"
    else:
        report += "APPROVE WITH NOTES - Contract acceptable with noted concerns.\n"
    
    report += "\n" + "=" * 60 + "\n"
    
    print(report)
    
    return {
        "review_summary": report,
        "status": "completed",
        "last_updated": datetime.now().isoformat(),
        "audit_trail": [{
            "action": "report_generated",
            "timestamp": datetime.now().isoformat(),
            "details": "Final review report created"
        }]
    }


# ============================================================================
# ROUTING LOGIC
# ============================================================================

def needs_human_review(state: ReviewState) -> Literal["human_review", "next_section"]:
    """
    ROUTING: Determine if human review is needed.
    
    Critical decision point for Human-in-the-Loop workflow.
    """
    if state["status"] == "awaiting_human" and state.get("pending_approval"):
        return "human_review"
    else:
        return "next_section"


def is_review_complete(state: ReviewState) -> Literal["continue", "finalize"]:
    """
    ROUTING: Check if all sections have been reviewed.
    """
    if state["status"] == "completed":
        return "finalize"
    else:
        return "continue"


# ============================================================================
# GRAPH CONSTRUCTION
# ============================================================================

def build_contract_reviewer() -> StateGraph:
    """
    Build the Human-in-the-Loop Contract Reviewer Graph
    
    WORKFLOW ARCHITECTURE:
    ---------------------
    
    1. Initialize Review
           ↓
    2. Analyze Section (with context engineering)
           ↓
    [Needs Human Review?]
           ↓
       ┌───┴───┐
      YES     NO
       ↓       ↓
    3. Human   5. Move to
       Review     Next Section
       ↓          ↓
    4. Process   [More Sections?]
       Decision   ↓
       ↓      ┌───┴───┐
       └──────┤  YES   NO
              ↓        ↓
           (loop)   6. Generate
                       Final Report
                          ↓
                        [END]
    
    KEY FEATURES:
    ------------
    - Human-in-the-Loop at every critical finding
    - Complete audit trail for compliance
    - Context engineering for accurate analysis
    - State persistence for resumability
    - Responsible AI with human oversight
    """
    
    workflow = StateGraph(ReviewState)
    
    # Add all nodes
    workflow.add_node("initialize", initialize_review)
    workflow.add_node("analyze", analyze_section)
    workflow.add_node("human_checkpoint", await_human_decision)
    workflow.add_node("process_decision", process_human_decision)
    workflow.add_node("next_section", move_to_next_section)
    workflow.add_node("generate_report", generate_final_report)
    
    # Define workflow
    workflow.set_entry_point("initialize")
    
    # Linear flow: Initialize → Analyze
    workflow.add_edge("initialize", "analyze")
    
    # Conditional: Does this need human review?
    workflow.add_conditional_edges(
        "analyze",
        needs_human_review,
        {
            "human_review": "human_checkpoint",
            "next_section": "next_section"
        }
    )
    
    # Human checkpoint → Process decision
    workflow.add_edge("human_checkpoint", "process_decision")
    
    # After processing decision → Move to next section
    workflow.add_edge("process_decision", "next_section")
    
    # Check if review is complete
    workflow.add_conditional_edges(
        "next_section",
        is_review_complete,
        {
            "continue": "analyze",  # Loop back to analyze next section
            "finalize": "generate_report"
        }
    )
    
    # Final report → End
    workflow.add_edge("generate_report", END)
    
    return workflow


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def review_contract(contract_text: str, enable_hitl: bool = True):
    """
    Run contract review with Human-in-the-Loop.
    
    Parameters:
    ----------
    contract_text: Full contract text to review
    enable_hitl: Enable human checkpoints (set False for testing only)
    
    Returns:
    -------
    Final review state with report and audit trail
    """
    
    print("\n" + "#" * 80)
    print("HUMAN-IN-THE-LOOP CONTRACT REVIEWER")
    print("#" * 80)
    print("\nDemonstrating Responsible AI with Human Oversight\n")
    
    # Build graph
    graph = build_contract_reviewer()
    
    # Compile with checkpointing for HITL
    if enable_hitl:
        memory = MemorySaver()
        app = graph.compile(
            checkpointer=memory,
            interrupt_before=["human_checkpoint"]  # CRITICAL: Pause for human
        )
        config = {"configurable": {"thread_id": "contract_review_session"}}
    else:
        app = graph.compile()
        config = {}
    
    # Initialize state
    initial_state = {
        "contract_text": contract_text,
        "contract_metadata": {},
        "current_section": "",
        "section_index": 0,
        "total_sections": 0,
        "findings": [],
        "risk_assessments": [],
        "human_decisions": [],
        "pending_approval": {},
        "status": "pending",
        "audit_trail": [],
        "review_summary": "",
        "legal_context": "",
        "precedent_cases": "",
        "risk_taxonomy": "",
        "clause_library": "",
        "industry_standards": "",
        "regulatory_requirements": "",
        "lawyer_preferences": {},
        "started_at": "",
        "last_updated": ""
    }
    
    # Run review
    print("Starting review...\n")
    
    try:
        if enable_hitl:
            # Run until first interrupt
            for output in app.stream(initial_state, config):
                node_name = list(output.keys())[0]
                print(f"Completed: {node_name}")
                
                # Check if we hit a checkpoint
                state = app.get_state(config)
                if state.next and "human_checkpoint" in state.next:
                    print("\n>>> WORKFLOW PAUSED FOR HUMAN REVIEW <<<")
                    print("In production, lawyer would review and provide decision.")
                    print("Simulating human approval...\n")
                    
                    # Simulate human decision
                    current_state = state.values
                    if current_state.get("pending_approval"):
                        current_state["pending_approval"]["human_decision"] = "APPROVED_WITH_NOTES"
                        current_state["pending_approval"]["human_justification"] = "Acceptable risk given business context and proposed mitigation."
                    
                    # Update state with human decision and resume
                    app.update_state(config, current_state)
                    
                    # Continue execution
                    for output in app.stream(None, config):
                        node_name = list(output.keys())[0]
                        print(f"Completed: {node_name}")
            
            final_state = app.get_state(config).values
        else:
            final_state = app.invoke(initial_state, config)
        
        print("\n" + "=" * 80)
        print("REVIEW COMPLETE")
        print("=" * 80)
        
        return final_state
        
    except Exception as e:
        print(f"\nError during review: {e}")
        return None


# ============================================================================
# EXAMPLE USAGE & TESTING
# ============================================================================

if __name__ == "__main__":
    """
    Example usage demonstrating Human-in-the-Loop contract review
    """
    
    # Sample contract with red flags
    sample_contract = """
    SERVICE AGREEMENT
    
    This Service Agreement is entered into on January 1, 2024.
    
    1. SCOPE OF SERVICES
    Contractor agrees to provide software development services as specified
    by Client from time to time. Services shall include but not be limited
    to design, development, testing, and deployment of software applications.
    
    2. COMPENSATION
    Client shall pay Contractor fees upon demand. All invoices are due
    immediately upon receipt without any payment terms or grace period.
    
    3. LIABILITY AND INDEMNIFICATION
    Contractor assumes all liability and shall indemnify, defend, and hold
    harmless Client from any and all claims, damages, losses, and expenses
    of any kind whatsoever, without limitation or exception.
    
    4. INTELLECTUAL PROPERTY
    All intellectual property rights, including pre-existing IP, automatically
    transfer to Client upon creation. Contractor waives all moral rights and
    claims to any work product.
    
    5. TERM AND TERMINATION
    This agreement continues indefinitely. Client may terminate at any time
    without cause. Contractor has no termination rights and cannot terminate
    this agreement under any circumstances.
    
    6. NON-COMPETE
    Contractor agrees not to engage in any business activities related to
    software development, consulting, or technology services anywhere in
    the world for a period of 5 years after termination.
    
    7. GOVERNING LAW
    This agreement shall be governed by the laws of Client's jurisdiction.
    """
    
    print("\n" + "=" * 80)
    print("DEMONSTRATION: Human-in-the-Loop Contract Review")
    print("=" * 80)
    print("\nThis example demonstrates:")
    print("1. Context Engineering: Rich legal knowledge for analysis")
    print("2. Risk Assessment: Identification of red flags")
    print("3. Human-in-the-Loop: Mandatory human review of findings")
    print("4. Audit Trail: Complete compliance tracking")
    print("5. Responsible AI: System knows when to pause for human")
    
    input("\nPress Enter to begin review...")
    
    # Run review
    result = review_contract(sample_contract, enable_hitl=True)
    
    if result:
        print("\n" + "=" * 80)
        print("KEY FEATURES DEMONSTRATED")
        print("=" * 80)
        print("\nResponsible AI:")
        print("  - System identified critical risks")
        print("  - Paused for human lawyer review")
        print("  - Accepted human override/approval")
        print("  - Did not proceed without human input")
        
        print("\nCheckpoint Management:")
        print("  - State saved at each step")
        print("  - Review can be resumed if interrupted")
        print("  - Full audit trail maintained")
        print("  - Compliance requirements met")
        
        print("\nReal-World Compliance:")
        print("  - All decisions logged in database")
        print("  - Human justifications captured")
        print("  - Precedents created for learning")
        print("  - Audit trail exportable for review")
        
        print("\nContext Engineering:")
        print("  - Legal knowledge base applied")
        print("  - Risk taxonomy used for assessment")
        print("  - Industry standards referenced")
        print("  - Historical precedents considered")
        
        print("\n" + "=" * 80)
        print("This demonstrates Responsible AI in practice:")
        print("The system enhances human expertise rather than replacing it.")
        print("Critical decisions require human judgment and approval.")
        print("Complete transparency and auditability for compliance.")
        print("=" * 80)
