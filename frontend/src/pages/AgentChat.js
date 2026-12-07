import React, { useState } from 'react';
import { Typography, Card, CardContent, TextField, Button, Box, Paper } from '@mui/material';
import axios from 'axios';

const API_URL = process.env.REACT_APP_API_URL || '';

function AgentChat() {
  const [query, setQuery] = useState('');
  const [chatHistory, setChatHistory] = useState([]);

  const handleSend = async () => {
    if (!query) return;
    
    const userMsg = { sender: 'User', text: query };
    setChatHistory(prev => [...prev, userMsg]);
    
    try {
      const res = await axios.post(`${API_URL}/api/chat`, { query });
      const botMsg = { sender: 'PMO Bot', text: res.data.response };
      setChatHistory(prev => [...prev, botMsg]);
    } catch (err) {
      setChatHistory(prev => [...prev, { sender: 'System', text: 'Error connecting to agent.' }]);
    }
    setQuery('');
  };

  return (
    <Box sx={{ maxWidth: 800, margin: 'auto', mt: 4 }}>
      <Typography variant="h4" gutterBottom>Centralized AI PMO Agent</Typography>
      <Paper sx={{ p: 2, height: 400, overflowY: 'auto', mb: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
        {chatHistory.map((msg, idx) => (
          <Box key={idx} sx={{ 
            alignSelf: msg.sender === 'User' ? 'flex-end' : 'flex-start',
            backgroundColor: msg.sender === 'User' ? '#e3f2fd' : '#f5f5f5',
            p: 1.5, borderRadius: 2, maxWidth: '80%'
          }}>
            <Typography variant="caption" color="textSecondary">{msg.sender}</Typography>
            <Typography>{msg.text}</Typography>
          </Box>
        ))}
      </Paper>
      <Box sx={{ display: 'flex', gap: 1 }}>
        <TextField fullWidth variant="outlined" placeholder="e.g., 'Schedule a triage meeting tomorrow' or 'I need a React Developer'" value={query} onChange={(e) => setQuery(e.target.value)} onKeyPress={(e) => e.key === 'Enter' && handleSend()} />
        <Button variant="contained" onClick={handleSend}>Send</Button>
      </Box>
    </Box>
  );
}
export default AgentChat;
