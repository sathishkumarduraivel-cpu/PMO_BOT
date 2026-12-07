import os
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from agent_orchestrator import PMOAgentOrchestrator

app = Flask(__name__)
CORS(app)

# Initialize the AI Agent Orchestrator
pmo_agent = PMOAgentOrchestrator()

@app.route('/api/chat', methods=['POST'])
def chat_with_bot():
    """
    Endpoint for Microsoft Teams / Web Dashboard Chat Interface.
    Receives natural language and routes it to the Agent.
    """
    data = request.json
    user_query = data.get('query', '')
    
    if not user_query:
        return jsonify({"error": "Query is required"}), 400
        
    try:
        # Pass to the Agentic Orchestrator
        result = pmo_agent.process_user_query(user_query)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
