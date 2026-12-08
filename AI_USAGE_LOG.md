
# VERITY – AI Usage Log

## 1. AI Integration
- AI technique: Machine Learning
- Algorithm: TF-IDF Vectorization + Logistic Regression
- Library: Scikit-learn 1.6.1
- Execution: Local machine (no paid API)

## 2. Purpose
Automatically classify uploaded documents into:
- Offer Letter
- Certificate
- Marksheet
- Identity Proof
- Other

## 3. Input and Output
- Input: OCR-extracted document text.
- Output: Predicted document category.
- Empty or insufficient text returns Unknown.

## 4. Workflow
1. User uploads a document.
2. OCR extracts text.
3. ML classifier processes the extracted text.
4. Predicted document type is stored in SQLite.
5. Result is returned through the API.

## 5. Limitations
- Training examples are a small demonstration dataset.
- Predictions are not proof of document authenticity.
- OCR errors can affect classification.
- Human review is required for uncertain documents.

## 6. Testing
- Automated classifier tests: 10
- Latest result: 10 passed.

## 7. Human Oversight
VERITY assists document review. Final authenticity decisions require independent verification and human assessment.

## 8. Development Assistance
ChatGPT was used for coding guidance, debugging assistance, test creation and documentation support. All generated changes are reviewed and tested by the developer.
