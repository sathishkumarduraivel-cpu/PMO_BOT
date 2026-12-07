import os
import json
from m365_integration import M365GraphClient
from powerbi_integration import PowerBIClient

# In a production environment, you would use LangChain or Semantic Kernel here.
# We are providing the Agentic structural pattern below.

class PMOAgentOrchestrator:
    def __init__(self):
        # Initialize Integrations with placeholder credentials
        self.m365 = M365GraphClient(
            client_id=os.getenv("AZURE_CLIENT_ID", "mock_id"),
            client_secret=os.getenv("AZURE_CLIENT_SECRET", "mock_secret"),
            tenant_id=os.getenv("AZURE_TENANT_ID", "mock_tenant")
        )
        self.pbi = PowerBIClient(access_token="mock_token")
        
        # Define available "Tools" for the LLM
        self.tools = {
            "schedule_meeting": self.m365.schedule_meeting,
            "get_portfolio_status": self.pbi.get_dataset_status,
            "allocate_resource": self.resource_sub_agent
        }

    def process_user_query(self, query):
        """
        The Agentic LLM Brain:
        1. Analyzes the natural language query.
        2. Determines intent.
        3. Invokes the correct sub-agents and tools (Function Calling).
        4. Synthesizes the response.
        """
        query_lower = query.lower()
        
        # Intent Routing Logic (Mocking an LLM's function calling)
        if "schedule" in query_lower or "meeting" in query_lower:
            return self.meeting_sub_agent(query)
        elif "status" in query_lower or "report" in query_lower:
            return self.reporting_sub_agent(query)
        elif "resource" in query_lower or "developer" in query_lower:
            return self.resource_sub_agent(query)
        else:
            return {"response": "I am your AI PMO Bot. How can I assist you with project tracking, resources, or meetings today?"}

    # --- SPECIALIZED SUB-AGENTS ---

    def meeting_sub_agent(self, context):
        # Extract intent using NLP (mocked here)
        # LLM would extract: subject="Defect Triage", start/end times, attendees
        print("Agent reasoning: Triggering Teams Meeting API via M365...")
        result = self.tools["schedule_meeting"](
            subject="Automated PMO Sync", 
            start_time="2026-12-05T10:00:00", 
            end_time="2026-12-05T10:30:00", 
            attendees=["dev_lead@company.com"]
        )
        return {"response": f"Meeting scheduled successfully. Teams Link: {result['meetingLink']}"}

    def reporting_sub_agent(self, context):
        # Integrates with the PPTX generator and Power BI
        print("Agent reasoning: Fetching RAG status from PowerBI and triggering PPT generation...")
        pbi_data = self.tools["get_portfolio_status"]("dataset_123")
        return {"response": f"The current portfolio health is {pbi_data['health']}. I have also generated the PPT status deck (available in the dashboard)."}

    def resource_sub_agent(self, context):
        # Analyzes RRFs and current Bench trackers in SharePoint
        print("Agent reasoning: Querying SharePoint Resource Tracker...")
        # Mock logic
        return {"response": "I have found 1 available React Developer on the bench (ID: EMP-092). Shall I allocate them to this project for the requested 3 months?"}
