"""
Parâmetros ajustáveis do app. Mude aqui, não no meio do código.
"""
# --- Separação e classificação de voltas (Etapa 2) ---
COMPARE_WINDOW_S = 1.0      # só comparamos voltas até 1 s da melhor; acima disso algo anormal aconteceu
SLOW_LAP_FACTOR = 1.07      # volta > 107% da melhor = muito lenta: serve só para registrar ajuste/calibragem
STOP_SPEED_KMH = 5.0        # abaixo disso o kart é considerado parado
PIT_STOP_MIN_S = 3.0        # parado por mais que isso no meio da sessão = parada no box
DIST_TOLERANCE = 0.03       # volta com distância 3% diferente da mediana = anomalia

# GoPro: telemetria lida no navegador (funciona hospedado e no celular).
ENABLE_GOPRO = True
# Vídeo onboard sincronizado (precisa do vídeo no servidor: só rodando no PC). Desligado por enquanto.
ENABLE_CAMERA = False

# Contas e planos: "off" (sem login) · "local" (teste, contas num arquivo no servidor) · "supabase" (produção).
# No Streamlit Cloud dá para trocar sem mexer no código: Settings › Secrets › ACCESS_MODE = "supabase".
ACCESS_MODE = "local"

# Vídeo (GoPro / vídeo com velocímetro): quantas voltas mais rápidas entram na análise.
TOP_LAPS_VIDEO = 5
