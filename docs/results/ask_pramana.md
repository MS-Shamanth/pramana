# Ask Pramana: answers at four moments of the demo replay

Model: gemma4:e2b through Ollama, on the build laptop (RTX 5050 Laptop GPU). Facts from the demo replay (synthetic inputs). 28 questions; the checker blocked 2 drafts; answer time median 0.3 s, slowest 0.5 s.

| Moment | Question | Answer | From |
|---|---|---|---|
| all sensors working | Can you see me? | Yes, the camera has seen you at the desk. You are sitting still. Nobody else is in view. | gemma4:e2b, 0.4 s |
| all sensors working | Am I typing? | Yes, you are typing. The microphone detected a typing-like sound, and the camera showed your hands at keyboard height facing the screen. | gemma4:e2b, 0.3 s |
| all sensors working | Is anyone talking? | No, nobody is speaking. The microphone detected no speech. | gemma4:e2b, 0.2 s |
| all sensors working | Am I sitting or walking? | You are sitting still. This is observed because the camera and the phone both indicate you are sitting still. | gemma4:e2b, 0.4 s |
| all sensors working | Is anyone else in the room? | No, nobody else is in view. The camera observed that nobody else is in view. | gemma4:e2b, 0.3 s |
| all sensors working | Which sensors are working? | The camera, microphone, and phone are all working. This is because all sensors are listed with an "OK" status. | gemma4:e2b, 0.5 s |
| all sensors working | What is happening right now? | You are at the desk and typing. Nobody else is in view, and nobody is speaking. | gemma4:e2b, 0.3 s |
| camera failed | Can you see me? | No, I cannot see you because the camera has failed. The microphone detected activity near the laptop and typing sounds. | gemma4:e2b, 0.4 s |
| camera failed | Am I typing? | Probably. Typing-like sounds were detected by the microphone. Visual confirmation is unavailable because the camera has failed. | gemma4:e2b, 0.3 s |
| camera failed | Is anyone talking? | No, nobody is speaking. The microphone detected no speech. | gemma4:e2b, 0.2 s |
| camera failed | Am I sitting or walking? | You are sitting still. This is based on the phone indicating you are still. The camera is unavailable for visual confirmation. | gemma4:e2b, 0.3 s |
| camera failed | Is anyone else in the room? | No, it is likely nobody else is in the room. This is based on remembered information. The camera is unavailable for visual confirmation. | gemma4:e2b, 0.4 s |
| camera failed | Which sensors are working? | The microphone and the phone are working. The camera has failed due to being blocked or dark. | gemma4:e2b, 0.3 s |
| camera failed | What is happening right now? | You are likely at the desk because activity was heard near the laptop. Typing sounds were detected, suggesting someone is typing nearby. Nobody is speaking, and there was no door or knock. | gemma4:e2b, 0.4 s |
| microphone failed | Can you see me? | Yes, you are at the desk. The camera has seen a person at the desk. | gemma4:e2b, 0.4 s |
| microphone failed | Am I typing? | Cannot tell whether you are typing. The camera shows your hands are not at keyboard height, and audio confirmation is unavailable. This is based on the camera. | gemma4:e2b, 0.4 s |
| microphone failed | Is anyone talking? | Cannot tell whether anyone is speaking. Audio confirmation unavailable. Nobody else is in view. Currently failed: microphone. | facts (draft blocked), 0.3 s |
| microphone failed | Am I sitting or walking? | You are sitting still. This is observed because the camera and the phone both indicate you are sitting still. | gemma4:e2b, 0.3 s |
| microphone failed | Is anyone else in the room? | No, nobody else is in view. This is observed by the camera. | gemma4:e2b, 0.2 s |
| microphone failed | Which sensors are working? | The camera and the phone are working. The microphone has failed. | gemma4:e2b, 0.3 s |
| microphone failed | What is happening right now? | You are at the desk. Cannot tell whether you are typing. Audio confirmation unavailable. Cannot tell whether anyone is speaking. Audio confirmation unavailable. Currently failed: microphone. | facts (draft blocked), 0.4 s |
| phone failed | Can you see me? | Yes, the camera has seen you at the desk. You are sitting still. | gemma4:e2b, 0.3 s |
| phone failed | Am I typing? | No, you are not typing. The microphone heard no typing sound, and the camera observed your hands at keyboard height. | gemma4:e2b, 0.3 s |
| phone failed | Is anyone talking? | No, nobody is speaking. The microphone heard no speech. | gemma4:e2b, 0.2 s |
| phone failed | Am I sitting or walking? | You are sitting still. This is observed because the camera saw you sitting still. | gemma4:e2b, 0.4 s |
| phone failed | Is anyone else in the room? | No, nobody else is in view. This is based on the camera observation. | gemma4:e2b, 0.3 s |
| phone failed | Which sensors are working? | The camera and the microphone are working. The phone sensor has failed. | gemma4:e2b, 0.3 s |
| phone failed | What is happening right now? | You are at the desk and sitting still. You are not typing and nobody else is in view. | gemma4:e2b, 0.3 s |

## Blocked drafts

- *microphone failed*, “Is anyone talking?”: “No, there is no speech. The microphone has failed, so audio confirmation is unavailable.” (states “Speech” as certain, but it is unknown)
- *microphone failed*, “What is happening right now?”: “You are at the desk and sitting still. You are not typing, and no one else is in view. The microphone has failed, so speech cannot be confirmed.” (states “Typing” as certain, but it is unknown)
