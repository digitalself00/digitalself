import apiClient from './client';

export const aiApi = {
  speechToTask: async (audioBlob, filename = 'voice_recording.webm') => {
    const formData = new FormData();
    formData.append('file', audioBlob, filename);

    const response = await apiClient.post('/api/ai/speech-to-task', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  chat: async (message) => {
    const response = await apiClient.post('/api/ai/chat', { message });
    return response.data;
  },

  transcribe: async (audioBlob, filename = 'chat_audio.webm') => {
    const formData = new FormData();
    formData.append('file', audioBlob, filename);

    const response = await apiClient.post('/api/ai/transcribe', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data.text;
  },

  textToSpeech: async (text, voice = 'nova') => {
    const response = await apiClient.post(
      '/api/ai/text-to-speech',
      { text, voice },
      { responseType: 'blob' }
    );
    return response.data;
  },
};
