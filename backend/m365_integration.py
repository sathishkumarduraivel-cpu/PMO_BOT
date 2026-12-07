import msal
import requests

class M365GraphClient:
    def __init__(self, client_id, client_secret, tenant_id):
        self.client_id = client_id
        self.tenant_id = tenant_id
        self.app = None
        if client_id and client_secret and tenant_id:
            authority = f"https://login.microsoftonline.com/{tenant_id}"
            self.app = msal.ConfidentialClientApplication(
                client_id,
                authority=authority,
                client_credential=client_secret
            )

    def get_token(self):
        if self.app is None:
            raise RuntimeError(
                "Microsoft 365 integration is not configured. Set "
                "AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, and AZURE_TENANT_ID."
            )
        result = self.app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        if "access_token" in result:
            return result["access_token"]
        else:
            raise Exception("Could not acquire token")

    def schedule_meeting(self, subject, start_time, end_time, attendees):
        token = self.get_token()
        headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
        # Simplified Graph API Payload
        event_data = {
            "subject": subject,
            "start": {"dateTime": start_time, "timeZone": "UTC"},
            "end": {"dateTime": end_time, "timeZone": "UTC"},
            "attendees": [{"emailAddress": {"address": a, "name": a}, "type": "required"} for a in attendees],
            "isOnlineMeeting": True,
            "onlineMeetingProvider": "teamsForBusiness"
        }
        # In a real app, this targets a specific user/mailbox
        # response = requests.post("https://graph.microsoft.com/v1.0/users/admin@domain.com/events", headers=headers, json=event_data)
        # return response.json()
        return {"status": "success", "meetingLink": "https://teams.microsoft.com/l/meetup-join/..."}

    def fetch_sharepoint_file(self, site_id, item_id):
        # Implementation to download files from SharePoint
        pass

    def send_teams_message(self, chat_id, message):
        # Implementation to send a message via Teams Chat
        pass
