# NPP_NER_Labeller
A Notepad++ PythonScript Plugin that creates JSONL files for training NER models (useful with spacy).

This plugin was [created using ChatGPT](https://chatgpt.com/share/69bc85fa-a91c-800e-b046-83194ebe443e).

### Setup Instructions
1. Install the "Python Script" plugin in Notepad++ (Plugins > Plugins Admin... > Check the box next to "PythonScript" > Install)
2. Copy the files from [PythonScript_TclTk_2.0.0.0_x64.zip](https://github.com/bruderstein/PythonScript/releases/download/v2.0.0/PythonScript_TclTk_2.0.0.0_x64.zip)\plugins\PythonScript\lib to C:\Program Files\Notepad++\plugins\PythonScript\lib
3. Copy NPP_NER_Labeller.py to ~\AppData\Roaming\Notepad++\plugins\config\PythonScript\scripts

You can now use the plugin clicking on its menu item (Plugins > Python Script > scripts > NPP_NER_Labeller)

### Screenshot

<img width="1920" height="1030" alt="NPP NER Labeller Screenshot" src="https://github.com/user-attachments/assets/b1e5ac3e-6c1e-4718-9132-d76eabec53e6" />

Clicking the "Export JSONL" button will produce a file with the following line of JSON

> ["The quick brown fox jumps over the lazy dog", [[0, 3, "ARTICLE"], [4, 9, "ADJECTIVE"], [10, 15, "ADJECTIVE"], [16, 19, "NOUN"], [20, 25, "VERB"], [26, 30, "PREPOSITION"], [31, 34, "ARTICLE"], [35, 39, "ADJECTIVE"], [40, 43, "NOUN"]]]
