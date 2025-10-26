import matplotlib.pyplot as plt
import seaborn as sns

df = cleaned_time_odd_data.csv
df.describe()

#2. visualise distribution of discrete variable
plt.figure(figsize=(12, 6))
sns.countplot(x="var", data=df)
plt.title("Distribution of Language Preference")
plt.xlabel("Language Preference")
plt.show()

#3. visualise distirbution of continuous variables
fig, axes = plt.subplots(2, 3, figsize=(18, 10))
axes = axes.flatten()

for i, col in enumerate(num_vars): # initialise num_vars
    sns.histplot(df[col], bins=50, kde=True, ax=axes[i])
    axes[i].set_title(f"Distribution of {col.replace('_', ' ').title()}")
    axes[i].set_xlabel(col.replace('_', ' ').title())
    axes[i].set_ylabel("Count")

plt.tight_layout()
plt.show()

#4. correlation analysis
hm = sns.heatmap(round(df[num_vars].corr(),2),
                 ax=ax,     
                 cmap="coolwarm",
                 annot=True,
                 linewidths=.05)

fig.subplots_adjust(top=0.93)

t = fig.suptitle('Correlation Heatmap', fontsize=14, fontweight='bold')