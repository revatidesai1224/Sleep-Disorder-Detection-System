# train_model.py
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier

# Sample training data for 5 sleep disorders
# Features: 12 arbitrary numeric features per user
# Labels: 0 = No disorder, 1 = Sleep Apnea, 2 = Insomnia, 3 = Narcolepsy, 4 = Restless Leg Syndrome

X_train = np.array([
    [1,2,1,3,2,1,1,2,3,1,2,3],  # No disorder
    [4,5,4,5,5,4,5,4,5,4,5,4],  # Sleep Apnea
    [2,3,3,2,3,2,3,3,2,3,2,3],  # Insomnia
    [5,5,5,5,5,5,5,5,5,5,5,5],  # Narcolepsy
    [3,4,3,4,3,4,3,4,3,4,3,4]   # Restless Leg Syndrome
]*20)  # repeat to get 100 rows

y_train = np.array([0,1,2,3,4]*20)

# Create and train RandomForestClassifier
clf = RandomForestClassifier(n_estimators=50, random_state=42)
clf.fit(X_train, y_train)

# Save the trained model
joblib.dump(clf, 'model/sleep_model.pkl')
print("Model trained and saved at model/sleep_model.pkl")
