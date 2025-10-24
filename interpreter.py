import sklearn
import pandas as pd
from sklearn.linear_model import LogisticRegression 
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score



# Llegim el fitxer CSV generat
df = pd.read_csv("./csv/Certificats.csv", sep=";", header=None, names=["ID", "Nom", "Especialitat", "Text"])

# Separem les característiques (text) i les etiquetes (especialitat)
df_text = df["Text"]
df_especialitat = df["Especialitat"]


# Dividim les dades en conjunts d'entrenament i de prova
X_train_text, X_test_text, y_train, y_test = train_test_split(
    df_text, df_especialitat, test_size=0.2, random_state=42, shuffle=True, stratify=df_especialitat
)

# Conjunt de validació (10% del total -> 12.5% del train)
X_train_text, X_val_text, y_train, y_val = train_test_split(
    X_train_text, y_train, test_size=0.125, random_state=42, shuffle=True, stratify=y_train
)

# Vectorització del text (només es fa fit amb train)
vectorizer = TfidfVectorizer()
X_train = vectorizer.fit_transform(X_train_text)
X_val = vectorizer.transform(X_val_text)
X_test = vectorizer.transform(X_test_text)

# Creació i entrenament del model (classificador)
# 'saga' permet multinomial amb matrius esparses
model = LogisticRegression(solver="saga", multi_class="multinomial", max_iter=2000)
model.fit(X_train, y_train)

# Validació
y_pred_val = model.predict(X_val)
print("Validació - Accuracy:", accuracy_score(y_val, y_pred_val))
print("Validació - Classification Report:\n", classification_report(y_val, y_pred_val))

# Prova
y_pred = model.predict(X_test)
print("Prova - Accuracy:", accuracy_score(y_test, y_pred))
print("Prova - Classification Report:\n", classification_report(y_test, y_pred))