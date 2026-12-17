"""
DAG : portnet_pipeline

Pipeline complet en 5 tâches :
  1. extract_data          -> génère le lot de données brutes du jour
  2. clean_data            -> nettoyage + modélisation en étoile (contrôles de cohérence)
  3. load_to_sqlite        -> chargement dans la base SQLite
  4a. export_for_powerbi   -> exporte les 6 CSV lus par Power BI (Accueil -> Actualiser)
  4b. check_sla_and_alert  -> contrôle des seuils SLA, alertes par type / bureau / agent

4a et 4b s'exécutent en parallèle après le chargement SQLite.
"""

from datetime import datetime, timedelta
import subprocess
import sys

try:                                        # Airflow 3
    from airflow.sdk import dag, task
except ImportError:                         # Airflow 2
    from airflow.decorators import dag, task

# Chemin du projet À L'INTÉRIEUR du conteneur Docker (pas ton PC Windows).
# Doit correspondre aux volumes montés dans docker-compose.yaml.
PROJECT_DIR = "/opt/airflow"


def run_script(script_name: str):
    """Exécute un script Python du projet et lève une erreur claire s'il échoue."""
    resultat = subprocess.run(
        [sys.executable, f"{PROJECT_DIR}/scripts/{script_name}"],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
    )
    print(resultat.stdout)
    if resultat.returncode != 0:
        print(resultat.stderr)
        raise RuntimeError(f"Le script {script_name} a échoué (code {resultat.returncode})")


@dag(
    dag_id="portnet_pipeline",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=1)},
    tags=["portnet", "bi"],
)
def portnet_pipeline():

    @task
    def extract_data():
        run_script("01_generate_data.py")

    @task
    def clean_data():
        run_script("02_clean_and_model.py")

    @task
    def load_to_sqlite():
        run_script("03_load_to_sqlite.py")

    @task
    def export_for_powerbi():
        run_script("06_export_for_powerbi.py")

    @task
    def check_sla_and_alert():
        run_script("04_check_sla.py")
    @task
    def score_risk():
        run_script("ml_predict.py")
    charge = extract_data() >> clean_data() >> load_to_sqlite()
    export = export_for_powerbi()
    sla = check_sla_and_alert()
    scoring = score_risk()
    charge >> [export, sla]
    [export, sla] >> scoring


portnet_pipeline()