# ==============================
# 🚀 SENTIMENT ANALYSIS TEST SCRIPT (FINAL)
# ==============================

import pandas as pd
import pickle
from sklearn.metrics import accuracy_score

print("🚀 Starting Sentiment Analysis Testing...\n")

# ==============================
# LOAD MODEL
# ==============================
model = pickle.load(open("sentiment_model.pkl", "rb"))
vectorizer = pickle.load(open("vectorizer.pkl", "rb"))

print("✅ Model loaded successfully!")

# DEBUG: Check what model predicts
print("\n🧠 Model classes:", model.classes_)


# ==============================
# LOAD DATASET
# ==============================
df = pd.read_csv("INSTAGRAM_REVIEWS.csv")

print("\n📂 Dataset loaded")
print("Columns:", df.columns)


# ==============================
# CLEAN DATA
# ==============================
df = df[['review_text', 'review_rating']].dropna()

# Take sample for speed
df = df.sample(1000, random_state=42)

df['review_text'] = df['review_text'].astype(str)

print("🧹 Rows selected:", len(df))


# ==============================
# 🔥 NORMALIZE LABEL FUNCTION (BULLETPROOF)
# ==============================
def normalize_label(label):
    label = str(label).strip().lower()

    # Numeric cases
    if label in ['1', '2']:
        return 'negative'
    elif label == '3':
        return 'neutral'
    elif label in ['4', '5']:
        return 'positive'

    # Text cases
    elif label in ['negative', 'neg']:
        return 'negative'
    elif label in ['neutral']:
        return 'neutral'
    elif label in ['positive', 'pos']:
        return 'positive'

    # Fallback
    return 'neutral'


# ==============================
# ACTUAL LABELS
# ==============================
df['actual_sentiment'] = df['review_rating'].apply(normalize_label)


# ==============================
# PREDICTION (FAST BATCH)
# ==============================
texts = df['review_text'].tolist()

vecs = vectorizer.transform(texts)
preds = model.predict(vecs)

df['predicted_sentiment'] = preds

# Normalize predicted too (just in case)
df['predicted_sentiment'] = df['predicted_sentiment'].apply(normalize_label)


# ==============================
# DEBUG CHECK (VERY IMPORTANT)
# ==============================
print("\n🔍 UNIQUE LABELS CHECK")

print("Actual labels:", set(df['actual_sentiment']))
print("Predicted labels:", set(df['predicted_sentiment']))


# ==============================
# SAMPLE OUTPUT
# ==============================
print("\n📊 SAMPLE RESULTS:\n")
print(df[['review_text', 'actual_sentiment', 'predicted_sentiment']].head(10))


# ==============================
# ACCURACY
# ==============================
acc = accuracy_score(df['actual_sentiment'], df['predicted_sentiment'])

print("\n🎯 FINAL ACCURACY:", acc)


# ==============================
# SAVE OUTPUT
# ==============================
df.to_csv("final_predictions.csv", index=False)

print("\n✅ Results saved to final_predictions.csv")
print("\n🎉 DONE SUCCESSFULLY!")