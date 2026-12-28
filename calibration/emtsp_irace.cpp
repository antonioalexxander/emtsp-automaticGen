#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <string>
#include <map>
#include <cmath>
#include <algorithm>
#include <limits>
#include <random>
#include <iomanip>
#include <stdexcept>
#include <chrono>
#include <cstdlib>


using namespace std;

// Alias para map<double, vector<int>>
using HistoryMap = std::map<double, std::vector<int>>;

// =============================================================
// PARÁMETROS Y CONSTANTES DEL MODELO
// =============================================================

// ===== PARÁMETROS GLOBALES =====
int    semilla = 0;
double timeLimit = 60.0;
double bks = 0.0;

bool   verbose = false;   // true: deja pasar los cout del solver (depuración)

// --- SA / TA ---
struct Params {
    double T        = 383.0;
    double alpha_t  = 0.9982;
    double p_tau    = 0.2276;
    double alpha_tau= 0.2019;
};

// --- Vecino más cercano ---
double p_vmc1 = 0.1947;
double p_vmc2 = 0.0159;
double p_vmc3 = 0.0097;
double p_vmc4 = 0.1149;
double p_vmc5 = 0.6647;

// --- Criterios aceptación e ILS ---
double cils = 0.2635;
int    iterMax = 8000;

double p_pert_ = 0.1315;

double p_per1_ = 0.1738;
double p_per2_ = 0.1372;
double p_per3_ = 0.0653;
double p_per4_ = 0.1491;
double p_per5_ = 0.4747;

double p_bl = 0.8235;

double p_bus1_ = 0.1202;
double p_bus2_ = 0.3127;
double p_bus3_ = 0.1999;
double p_bus4_ = 0.0805;
double p_bus5_ = 0.2438;
double p_bus6_ = 0.0429;

double p_opt   = 1.3959;
double p_swap  = 1.0562;
double p_opt1  = 1.1293;
double p_swap1 = 1.2119;
double p_opt2  = 1.4968;
double p_swap2 = 1.0456;

int    eliteSize   = 12;
double p_rei_elite = 0.7037;

int    ca = 0;

int    it_T   = 10;
int    it_tau = 10;

double p_rei  = 0.7047;
double p_rei1 = 0.1480;
double p_rei2 = 0.1473;

double p_rei_ca = 0.0996; 

int it_rei = 8000;


// =============================================================
// ESTRUCTURA DE INSTANCIA Y LECTURA (ADAPTADO A PYTHON)
// =============================================================

struct Instance {
    int n = 0;                      // Total nodos (incluye depósito)
    double D_total = 0.0;           // Suma total de demandas
    double dnn = 0.0;               // Distancia promedio al vecino más cercano (escala de la heurística 4)
    
    vector<int> demanda;            // Vector de demandas
    vector<vector<double>> dist;    // Matriz de distancias
    
    // Campos auxiliares (mantenidos por compatibilidad si los usas en otro lado)
    vector<int> servicio;   
    
    double distancia(int i, int j) const{
        return dist[i][j];
    }
};

// Función auxiliar para obtener el nombre del archivo
string getFilename(const string& path) {
    size_t sep = path.find_last_of("/\\");
    if (sep != string::npos) {
        return path.substr(sep + 1);
    }
    return path;
}

// ================== PARSER DE INSTANCIA ==================

bool loadInstance(const string& basePath, Instance& ins, ostream& log = cerr) {
    // Limpiar datos previos
    ins.demanda.clear();
    ins.dist.clear();
    ins.servicio.clear();
    ins.D_total = 0;
    
    string filename = getFilename(basePath);
    const double INF = numeric_limits<double>::infinity();

    // =======================================================
    // CASO 1: Instancias tipo "A" (Lectura de Matriz)
    // =======================================================
    if (filename.find("A") != string::npos) {
        string fullPath = basePath + ".txt";
        cout << "--- CARGANDO TIPO A (Matriz): " << fullPath << " ---" << endl;
        
        ifstream fin(fullPath);
        if (!fin.is_open()) {
            // Intento de respaldo sin carpeta
            fullPath = basePath + ".txt";
            fin.open(fullPath);
            if (!fin.is_open()) {
                log << "ERROR: No se pudo abrir: " << fullPath << endl;
                return false;
            }
        }

        int n_clientes;
        if (!(fin >> n_clientes)) return false;
        
        ins.n = n_clientes + 1; // Total = Clientes + Depósito (0)
        
        ins.dist.assign(ins.n, vector<double>(ins.n, INF));
        ins.demanda.assign(ins.n, 0);
        ins.servicio.assign(ins.n, 0);

        string temp;
        for(int i=0; i<4; ++i) fin >> temp; 

        // C) LEER MATRIZ
        for (int i = 0; i < ins.n; ++i) {
            for (int j = 0; j < ins.n; ++j) {
                double val;
                fin >> val;

                if (i == j) {
                    ins.dist[i][j] = INF; 
                } else {
                    // ESCALADO: Dividir por 10000.0 en este formato
                    ins.dist[i][j] = round(val / 10000.0);
                }
            }
        }

        string line;
        getline(fin, line); // Consumir el salto de línea pendiente

        while (getline(fin, line)) {
            stringstream ss(line);
            vector<string> parts;
            string part;
            while (ss >> part) parts.push_back(part);

            // Formato esperado: ID Nombre ... Demanda ...
            // Usamos la lógica de la posición -4
            if (parts.size() >= 6) {
                try {
                    int id = stoi(parts[0]);
                    int dem = stoi(parts[parts.size() - 4]); // Antepenúltimo número
                    
                    if (id >= 0 && id < ins.n) {
                        ins.demanda[id] = dem;
                    }
                } catch (...) {}
            }
        }
        fin.close();
    } 
    // =======================================================
    // CASO 2: Coordenadas (Tipos "R" u otros)
    // =======================================================
    else {
        vector<double> coord_x, coord_y;

        string coordPath = "instances/" + basePath + ".txt";
        ifstream fCoord(coordPath);
        if (!fCoord.is_open()) {
            log << "No se pudo abrir coords: " << coordPath << "\n";
            return false;
        }

        string line;
        while (getline(fCoord, line)) {
            stringstream ss(line);
            string tag; 
            double x, y;
            if (ss >> tag >> x >> y) {
                coord_x.push_back(x);
                coord_y.push_back(y);
            }
        }
        fCoord.close();

        ins.n = (int)coord_x.size();
        ins.demanda.assign(ins.n, 0);
        ins.servicio.assign(ins.n, 0);

        string demPath = "instances/" + basePath + "dem.txt";
        ifstream fDem(demPath);
        if (fDem.is_open()) {
            int idx = 0;
            while (getline(fDem, line) && idx < ins.n) {
                stringstream ss(line);
                string tag;
                int dem;
                if (ss >> tag >> dem) {
                    ins.demanda[idx] = dem; 
                    idx++;
                }
            }
            fDem.close();
        } else {
            log << "Advertencia: No se encontro archivo dem.txt (" << demPath << ")\n";
        }

        ins.dist.assign(ins.n, vector<double>(ins.n, 0.0));
        bool isTypeR = (filename.find("R") != string::npos);

        for (int i = 0; i < ins.n; ++i) {
            for (int j = 0; j < ins.n; ++j) {
                if (i == j) {
                    ins.dist[i][j] = INF;
                } else {
                    double dx = coord_x[i] - coord_x[j];
                    double dy = coord_y[i] - coord_y[j];
                    double euclidean = sqrt(dx*dx + dy*dy);
                    ins.dist[i][j] = isTypeR ? floor(euclidean) : ceil(euclidean);
                }
            }
        }
    }

    // Calcular Demanda Total
    ins.D_total = 0;
    for (int d : ins.demanda) {
        ins.D_total += d;
    }

    // Distancia promedio al vecino más cercano (la usa la heurística 4 del vecino más cercano)
    ins.dnn = 0.0;
    if (ins.n > 1) {
        for (int a = 0; a < ins.n; ++a) {
            double mn = numeric_limits<double>::max();
            for (int b = 0; b < ins.n; ++b) {
                if (a != b) mn = min(mn, ins.dist[a][b]);
            }
            ins.dnn += mn;
        }
        ins.dnn /= ins.n;
    }

    return true;
}

double costoTotal(const vector<int>& ruta_original, const Instance& ins) {
    // 1. Trabajamos sobre una copia para poder rotarla sin dañar la original
    vector<int> ruta = ruta_original;

    // 2. Flujo inicial (usamos el precalculado D_total)
    double flujo = ins.D_total; 
    
    // w = math.ceil(0.1 * flujo)
    double w = ceil(0.1 * flujo);

    // 3. Buscar índice del 0 y Rotar
    auto it = find(ruta.begin(), ruta.end(), 0);
    
    // Si encontramos el 0, rotamos el vector para que el 0 quede al principio
    if (it != ruta.end()) {
        std::rotate(ruta.begin(), it, ruta.end());
    }

    double costo = 0.0;
    int tam = ruta.size();

    // 4. Bucle principal
    for (int i = 0; i < tam; ++i) {
        int a = ruta[i];
        int b = ruta[(i + 1) % tam];
        double dist = ins.distancia(a,b);

        // costo += dist * (w + flujo)
        costo += dist * (w + flujo);

        // flujo -= demanda[b]
        flujo -= ins.demanda[b];
    }
    
    return costo;
}

// ==========================================
// FUNCION VECINO MAS CERCANO V2
// ==========================================
// Respaldo de la construcción: primer nodo aún no visitado (si ningún candidato fue válido)
static int primeroLibre(const vector<bool>& seleccionada) {
    for (int i = 0; i < (int)seleccionada.size(); ++i) {
        if (!seleccionada[i]) return i;
    }
    return -1;
}

vector<int> vecinoMasCercano_v2(int n, const Instance& instancia) {
    // 1. Inicialización
    int desde = rand() % n; 
    
    double flujo = instancia.D_total;
    double w = ceil(0.1 * flujo);
    
    int actual = desde;
    vector<int> ciudad;
    ciudad.reserve(n);
    ciudad.push_back(desde);
    
    vector<bool> seleccionada(n, false);
    seleccionada[actual] = true;

    double prob = (double)rand() / RAND_MAX;
    const double INF = numeric_limits<double>::max();

    // ---------------------------------------------------------
    // OPCION 1: Distancia
    // ---------------------------------------------------------
    if (prob < p_vmc1) {
        while (ciudad.size() < n) {
            double min_val = INF;
            int siguiente = -1;

            for (int candidata = 0; candidata < n; ++candidata) {
                if (!seleccionada[candidata] && candidata != actual) {
                    double costo = instancia.dist[actual][candidata];
                    if (costo < min_val) {
                        min_val = costo;
                        siguiente = candidata;
                    }
                }
            }
            if (siguiente == -1) siguiente = primeroLibre(seleccionada);
            if (siguiente != -1) {
                ciudad.push_back(siguiente);
                seleccionada[siguiente] = true;
                actual = siguiente;
            }
        }
        if (verbose) cerr << "Eligio Heuristica de Distancia" << endl;
    }

    // ---------------------------------------------------------
    // OPCION 2: Flujo Mayor a Menor (Greedy: el que descarga mas demanda)
    // ---------------------------------------------------------
    else if (prob < p_vmc2 + p_vmc1) {
        while (ciudad.size() < n) {
            double min_val = INF;
            int siguiente = -1;

            for (int candidata = 0; candidata < n; ++candidata) {
                if (!seleccionada[candidata] && candidata != actual) {
                    // costo = flujo - demanda (queremos minimizar esto -> maximizar demanda)
                    double costo = flujo - instancia.demanda[candidata];
                    if (costo < min_val) {
                        min_val = costo;
                        siguiente = candidata;
                    }
                }
            }
            if (siguiente == -1) siguiente = primeroLibre(seleccionada);
            if (siguiente != -1) {
                ciudad.push_back(siguiente);
                seleccionada[siguiente] = true;
                actual = siguiente;
                flujo -= instancia.demanda[siguiente];
            }
        }
        if (verbose) cerr << "Eligio Heuristica de Flujo Mayor a Menor" << endl;
    }

    // ---------------------------------------------------------
    // OPCION 3: Flujo Menor a Mayor (Greedy: demanda pequeña primero)
    // ---------------------------------------------------------
    else if (prob < p_vmc3 + p_vmc2 + p_vmc1) {
        while (ciudad.size() < n) {
            double min_val = INF;
            int siguiente = -1;

            for (int candidata = 0; candidata < n; ++candidata) {
                if (!seleccionada[candidata] && candidata != actual) {
                    double costo = instancia.demanda[candidata];
                    if (costo < min_val) {
                        min_val = costo;
                        siguiente = candidata;
                    }
                }
            }
            if (siguiente == -1) siguiente = primeroLibre(seleccionada);
            if (siguiente != -1) {
                ciudad.push_back(siguiente);
                seleccionada[siguiente] = true;
                actual = siguiente;
            }
        }
        if (verbose) cerr << "Eligio Heuristica de Flujo Menor a Mayor" << endl;
    }

    // ---------------------------------------------------------
    // OPCION 4: Costo de la F.O. con ahorro de flujo
    //   Cada nodo visitado baja el flujo de todos los arcos que quedan. Al costo del arco
    //   se le resta el ahorro estimado: demanda * dnn * (arcos restantes), con dnn = distancia
    //   típica de un arco (vecino más cercano). lambda_flujo pondera ese ahorro.
    // ---------------------------------------------------------
    else if (prob < p_vmc4 + p_vmc3 + p_vmc2 + p_vmc1) {
        const double lambda_flujo = 0.5;
        
        while (ciudad.size() < n) {
            double min_val = INF;
            int siguiente = -1;

            for (int candidata = 0; candidata < n; ++candidata) {
                if (!seleccionada[candidata] && candidata != actual) {
                    double costo = instancia.dist[actual][candidata] * (w + flujo)
                                 - lambda_flujo * instancia.demanda[candidata] * instancia.dnn * (double)(n - (int)ciudad.size());
                    if (costo < min_val) {
                        min_val = costo;
                        siguiente = candidata;
                    }
                }
            }
            if (siguiente == -1) siguiente = primeroLibre(seleccionada);
            if (siguiente != -1) {
                ciudad.push_back(siguiente);
                seleccionada[siguiente] = true;
                actual = siguiente;
                flujo -= instancia.demanda[siguiente];
            }
        }
        
        // Rotacion aleatoria al final
        int idx_cambio = rand() % n;
        // rota el vector: el elemento en idx_cambio pasa a ser el primero
        std::rotate(ciudad.begin(), ciudad.begin() + idx_cambio, ciudad.end());
        
        if (verbose) cerr << "Eligio Heuristica de Costo F.O." << endl;
    }

    // ---------------------------------------------------------
    // OPCION 5: Randomizada / Tolerante
    // ---------------------------------------------------------
    else {
        while (ciudad.size() < n) {
            double min_val = INF;
            int siguiente = -1;
            
            for (int candidata = 0; candidata < n; ++candidata) {
                if (!seleccionada[candidata] && candidata != actual) {
                    
                    double costo = instancia.dist[actual][candidata] * (w + flujo);
                    double prob_hc = (double)rand() / RAND_MAX;

                    // Logica de tolerancia
                    if (ciudad.size() < n / 2.0) { // Primeros nodos
                        if (prob_hc <= 0.2) {
                            if (costo < min_val * 1.5) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        } else if (prob_hc <= 0.5) {
                            if (costo < min_val * 1.3) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        } else {
                            if (costo < min_val) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        }
                    } else { // Segundos nodos (más estricto)
                        if (prob_hc <= 0.2) {
                            if (costo < min_val * 1.15) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        } else if (prob_hc <= 0.5) {
                            if (costo < min_val * 1.10) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        } else {
                            if (costo < min_val) {
                                min_val = costo;
                                siguiente = candidata;
                            }
                        }
                    }
                }
            }

            if (siguiente == -1) siguiente = primeroLibre(seleccionada);
            if (siguiente != -1) {
                ciudad.push_back(siguiente);
                seleccionada[siguiente] = true;
                actual = siguiente;
                flujo -= instancia.demanda[siguiente];
            }
        }

        // Rotacion aleatoria al final
        int idx_cambio = rand() % n;
        std::rotate(ciudad.begin(), ciudad.begin() + idx_cambio, ciudad.end());
        
        // cout << "Eligio Heuristica Randomizada" << endl;
    }

    return ciudad;
}

// Solución inicial y reinicio total: siempre vecino más cercano (vecinoMasCercano_v2),
// que elige una de las 5 heurísticas según el peso p_vmc1..p_vmc5 (los calibra iRACE).
vector<int> construirSolucionInicial(const Instance& ins, mt19937& rng) {
    (void)rng;   // vecinoMasCercano_v2 usa rand(), sembrado con srand(semilla) en ILS()
    return vecinoMasCercano_v2(ins.n, ins);
}

double DosOpt_VM(vector<int>& ciudad, double costo, const Instance& ins) {
    int n = ciudad.size();
    
    // Validacion inicial
    // w = math.ceil(0.1 * sum(demanda)) -> Usamos ins.D_total optimizado
    double w = ceil(0.1 * ins.D_total);
    double nuevo_total = costo;

    // 1. Encontrar indice del 0
    auto it0 = find(ciudad.begin(), ciudad.end(), 0);
    if (it0 == ciudad.end()) {
        // En C++ lanzamos error asi, o retornamos -1
        cerr << "Error: La ruta no contiene el nodo 0." << endl;
        return -1.0; 
    }

    // Guardamos donde estaba el 0 para restaurar al final
    // distance calcula el indice entero desde el inicio
    int idx0 = distance(ciudad.begin(), it0);

    // 2. Rotar para que el 0 quede en la posicion 0
    // Python: ruta_rotada = ciudad[idx0:] + ciudad[:idx0]
    std::rotate(ciudad.begin(), it0, ciudad.end());

    // 3. Precalcular flujo acumulado
    vector<double> flujo_acumulado(n, 0.0);
    double flujo_temp = 0.0;
    
    // Bucle inverso: range(n - 2, -1, -1)
    for (int k = n - 2; k >= 0; --k) {
        // En tu logica python: if k == n or k == n-1 -> flujo 0
        // Como el loop arranca en n-2, no necesitamos ese IF.
        flujo_temp += ins.demanda[ciudad[k + 1]];
        flujo_acumulado[k] = flujo_temp;
    }

    // 4. Doble bucle (2-Opt)
    // i range(0, n-2)
    for (int i = 0; i < n - 2; ++i) {
        double flujo_inicial = flujo_acumulado[i];

        // j range(i+1, n)
        for (int j = i + 1; j < n; ++j) {
            
            // Skip caso extremo que no cambia nada en ciclos
            if (i == 0 && j == n - 1) continue;

            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;
            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            // Evaluar segmento
            // k range(j - i + 1)
            int len_segmento = j - i + 1;
            bool podado = false;

            for (int k = 0; k < len_segmento; ++k) {
                // --- ARCO ORIGINAL ---
                int u1 = ciudad[i + k];
                int v1 = ciudad[(i + k + 1) % n];
                
                double d1 = ins.distancia(u1,v1);
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // --- ARCO INVERTIDO ---
                int u2, v2;
                if (k == 0) {
                    u2 = ciudad[i];
                    v2 = ciudad[j];
                } else if (k > 0 && k < (j - i)) {
                    u2 = ciudad[j - k + 1];
                    v2 = ciudad[j - k];
                } else { // k == (j - i)
                    u2 = ciudad[i + 1];
                    v2 = ciudad[(j + 1) % n];
                }

                double d2 = ins.distancia(u2,v2);
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Poda (Pruning)
                // Asumo que p_opt es una variable global o definela localmente
                if (costo_nuevo > costo_actual * p_opt) { // p_opt debe estar definido
                    podado = true;
                    break;
                }
            }

            if (podado) continue;

            // Si mejora
            if (costo_nuevo < costo_actual) {
                double mejora = costo_actual - costo_nuevo;
                
                // Python: ruta[i+1 : j+1] = ruta[i+1 : j+1][::-1]
                // C++: std::reverse toma iteradores [inicio, fin)
                std::reverse(ciudad.begin() + i + 1, ciudad.begin() + j + 1);
                    
                // Recalcular flujo acumulado (necesario porque cambio la ruta)
                flujo_temp = 0.0;
                for (int k = n - 2; k >= 0; --k) {
                    flujo_temp += ins.demanda[ciudad[k + 1]];
                    flujo_acumulado[k] = flujo_temp;
                }

                nuevo_total -= mejora;

                // Prints de debug (opcionales)
                // cout << "Mejora encontrada 2-OPT. Nuevo costo: " << nuevo_total << endl;
            }
        }
    }

    // 5. Restaurar la rotacion original
    // Python: ciudad[:] = ruta_rotada[-idx0:] + ruta_rotada[:-idx0]
    // Esto equivale a rotar a la derecha idx0 posiciones (o izquierda n - idx0)
    if (idx0 > 0) {
        std::rotate(ciudad.begin(), ciudad.begin() + (n - idx0), ciudad.end());
    }

    return nuevo_total;
}

double DosOptSwap_VM(vector<int>& ciudad, double costo, const Instance& ins) {
    const double INF = numeric_limits<double>::infinity();
    int n = (int)ciudad.size();
    
    // 1. Validaciones idénticas al PTSP
    if (n == 0) return INF;

    int idx0 = -1;
    for (int i = 0; i < n; ++i) {
        if (ciudad[i] == 0) {
            idx0 = i;
            break;
        }
    }
    if (idx0 == -1) {
        cerr << "Error: La ruta no contiene el nodo 0." << endl;
        return INF;
    }

    // 2. Configuración del problema VM
    double w = ceil(0.1 * ins.D_total);
    double nuevo_total = costo;

    // 3. Crear COPIA y rotar (Igual que PTSP, más seguro que modificar 'ciudad' directo)
    vector<int> ruta_rotada = ciudad;
    std::rotate(ruta_rotada.begin(), ruta_rotada.begin() + idx0, ruta_rotada.end());

    // 4. Precalcular flujo acumulado
    vector<double> flujo_acumulado(n, 0.0);
    double flujo = 0.0;
    for (int k = n - 2; k >= 0; --k) {
        flujo += ins.demanda[ruta_rotada[k + 1]];
        flujo_acumulado[k] = flujo;
    }

    // 5. Bucles Principales
    for (int i = 0; i < n - 2; ++i) {
        for (int j = i + 1; j < n; ++j) {

            if (i == 0 && j == n - 1) continue;

            // IMPORTANTE: Tomamos el flujo inicial AQUÍ, dentro del bucle j
            double flujo_inicial = flujo_acumulado[i];
            
            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;

            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            // Evaluar segmento (k recorre desde 0 hasta la diferencia j-i)
            // Esto evalúa TODOS los arcos afectados por el cambio de flujo
            int largoSegmento = j - i + 1;

            for (int k = 0; k < largoSegmento; ++k) {
                // ---- Arco Original ----
                int u1 = ruta_rotada[i + k];
                int v1 = ruta_rotada[(i + k + 1) % n];

                double d1 = ins.dist[u1][v1];
                
                // Tu fórmula de costo VM:
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // ---- Arco Nuevo (Swap Logic) ----
                int u2, v2;

                // Lógica de topología idéntica a PTSP
                if (largoSegmento >= 4) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j];
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 2];
                    } else if (k > 1 && k < (j - i - 1)) {
                        u2 = ruta_rotada[i + k]; v2 = ruta_rotada[i + k + 1];
                    } else if (k == (j - i - 1)) {
                        u2 = ruta_rotada[j - 1]; v2 = ruta_rotada[i + 1];
                    } else { // k == (j - i)
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n];
                    }
                } 
                else if (largoSegmento == 3) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j];
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 1];
                    } else { // k == 2
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n];
                    }
                } 
                else { // largoSegmento == 2
                    u2 = u1; v2 = v1; // Swap adyacente simétrico
                }

                double d2 = ins.dist[u2][v2];
                
                // Tu fórmula de costo VM para el nuevo arco:
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Poda (Usamos p_swap global o definido)
                if (costo_nuevo > costo_actual * p_swap) { 
                    break;
                }
            }

            // Si hay mejora
            if (costo_nuevo < costo_actual - 1e-9) { // Tolerancia pequeña
                double mejora = costo_actual - costo_nuevo;
                
                    
                // Aplicar Swap en el vector de trabajo
                std::swap(ruta_rotada[j], ruta_rotada[i + 1]);

                // Recalcular flujos completamente (igual que PTSP)
                flujo = 0.0;
                for (int k = n - 2; k >= 0; --k) {
                    flujo += ins.demanda[ruta_rotada[k + 1]];
                    flujo_acumulado[k] = flujo;
                }

                nuevo_total -= mejora;
            }
        }
    }

    // 6. Restaurar rotación y devolver a 'ciudad' (Igual que PTSP)
    vector<int> ciudad_final = ruta_rotada;
    
    // Rotar a la derecha para restaurar la posición original del 0
    // (end - idx0) hace el efecto inverso de rotar (begin + idx0)
    std::rotate(ciudad_final.begin(), ciudad_final.end() - idx0, ciudad_final.end());

    // Asignación eficiente
    ciudad = std::move(ciudad_final);

    return nuevo_total;
}

double DosOpt1_VM(std::vector<int>& ciudad, double costo, const Instance& ins) {
    const double INF = std::numeric_limits<double>::infinity();

    int n = (int)ciudad.size();
    if (n == 0) return INF;

    // 1. Verificar nodo 0
    int idx0 = -1;
    for (int i = 0; i < n; ++i) {
        if (ciudad[i] == 0) {
            idx0 = i;
            break;
        }
    }
    if (idx0 == -1) {
        std::cerr << "DosOpt1_VM: Error, ruta sin nodo 0." << std::endl;
        return INF;
    }

    // Configuración
    double w = std::ceil(0.1 * ins.D_total);
    
    // 2. Rotar ruta (Trabajar sobre copia)
    std::vector<int> ruta_rotada = ciudad;
    std::rotate(ruta_rotada.begin(), 
                ruta_rotada.begin() + idx0, 
                ruta_rotada.end()); 

    // 3. Precalcular flujos
    std::vector<double> flujo_acumulado(n, 0.0);
    double flujo = 0.0;
    for (int k = n - 2; k >= 0; --k) {
        flujo += ins.demanda[ruta_rotada[k + 1]];
        flujo_acumulado[k] = flujo;
    }

    // Variables para Best Improvement
    int aux_i = -1;
    int aux_j = -1;
    double best_move_cost = costo; // El mejor costo encontrado inicia como el actual

    // 4. Bucle Principal
    for (int i = 0; i < n - 2; ++i) {
        for (int j = i + 1; j < n; ++j) {
            
            if (i == 0 && j == n - 1) continue;

            double flujo_inicial = flujo_acumulado[i];
            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;

            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            // Evaluar segmento completo (incluyendo conexiones)
            // k recorre desde 0 hasta la longitud del segmento a invertir + conexiones
            for (int k = 0; k <= (j - i); ++k) {
                // --- ARCO ORIGINAL ---
                int u1 = ruta_rotada[i + k];
                int v1 = ruta_rotada[(i + k + 1) % n];

                double d1 = ins.dist[u1][v1];
                
                // Formula VM
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // --- ARCO INVERTIDO ---
                int u2, v2;
                if (k == 0) {
                    u2 = ruta_rotada[i];         // Inicio conecta con...
                    v2 = ruta_rotada[j];         // ... el final del segmento original
                } else if (k > 0 && k < (j - i)) {
                    u2 = ruta_rotada[j - k + 1]; // Nodos internos invertidos
                    v2 = ruta_rotada[j - k];
                } else { // k == (j - i)
                    u2 = ruta_rotada[i + 1];     // El "nuevo" final conecta con...
                    v2 = ruta_rotada[(j + 1) % n]; // ... el resto de la ruta
                }

                double d2 = ins.dist[u2][v2];
                
                // Formula VM
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Poda
                if (costo_nuevo > costo_actual * p_opt1) {
                    break;
                }
            }

            // Verificar si mejora
            // Nota: En Best Improvement comparamos contra el MEJOR global encontrado (best_move_cost),
            // no solo contra el costo actual del arco.
            if (costo_nuevo < costo_actual) {
                double mejora = costo_actual - costo_nuevo;
                double candidato = costo - mejora;

                if (candidato < best_move_cost) {
                    best_move_cost = candidato;
                    aux_i = i;
                    aux_j = j;
                }
            }
        }
    }

    // 5. Aplicar el MEJOR movimiento al final
    if (aux_i != -1 && aux_j != -1) {
        // Invertir segmento en la copia rotada
        std::reverse(ruta_rotada.begin() + (aux_i + 1), 
                     ruta_rotada.begin() + (aux_j + 1));

        // Restaurar rotación original
        std::vector<int> ciudad_final = ruta_rotada;
        std::rotate(ciudad_final.begin(), 
                    ciudad_final.end() - idx0, 
                    ciudad_final.end());

        // Actualizar vector original
        ciudad = std::move(ciudad_final);
    }

    return best_move_cost;
}

double DosOptSwap1_VM(std::vector<int>& ciudad, double costo, const Instance& ins) {
    const double INF = std::numeric_limits<double>::infinity();

    int n = (int)ciudad.size();
    if (n == 0) return INF;

    // 1. Verificamos que la ruta contiene el depósito 0
    int idx0 = -1;
    for (int i = 0; i < n; ++i) {
        if (ciudad[i] == 0) {
            idx0 = i;
            break;
        }
    }
    if (idx0 == -1) {
        std::cerr << "DosOptSwap1_VM: La ruta no contiene el nodo 0 (deposito).\n";
        return INF;
    }

    // Configuración VM
    double w = std::ceil(0.1 * ins.D_total);

    // 2. Rotamos la ruta para que comience en el depósito (Trabajamos sobre copia)
    std::vector<int> ruta_rotada = ciudad;
    std::rotate(ruta_rotada.begin(),
                ruta_rotada.begin() + idx0,
                ruta_rotada.end());  // Ahora ruta_rotada[0] == 0

    // 3. Precalcular flujo acumulado
    std::vector<double> flujo_acumulado(n, 0.0);
    double flujo = 0.0;
    for (int k = n - 2; k >= 0; --k) {
        flujo += ins.demanda[ruta_rotada[k + 1]];
        flujo_acumulado[k] = flujo;
    }

    // Variables para Best Improvement
    int aux_i = -1;
    int aux_j = -1;
    double best_move_cost = costo; // El mejor costo encontrado (inicialmente el actual)

    // 4. Bucle Principal (Best Improvement)
    // Nota: Tu Python usaba range(0, n-2), el código de referencia usaba i=1.
    // He dejado i=0 para respetar la lógica de tu problema original.
    for (int i = 0; i < n - 2; ++i) {        
        for (int j = i + 1; j < n; ++j) {

            if (i == 0 && j == n - 1) {
                continue;
            }

            // Tomamos el flujo inicial del vector precalculado
            double flujo_inicial     = flujo_acumulado[i];
            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;

            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            int segment_len = j - i + 1;
            bool break_temprano = false;

            // 5. Bucle Interno (Evaluar segmento afectado)
            for (int k = 0; k < segment_len; ++k) {
                // ---- Arco original ----
                int u1 = ruta_rotada[i + k];
                int v1 = ruta_rotada[(i + k + 1) % n];

                double d1 = ins.dist[u1][v1];
                
                // Tu formula de costo original
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // ---- Arco con swap (u2, v2) ----
                // Lógica topológica idéntica a PTSP_1 para Intercambio de Nodos
                int u2, v2;

                if (segment_len >= 4) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j]; // i -> j
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 2]; // j -> i+2
                    } else if (k > 1 && k < (j - i - 1)) {
                        u2 = ruta_rotada[i + k]; v2 = ruta_rotada[i + k + 1]; // intermedios
                    } else if (k == (j - i - 1)) {
                        u2 = ruta_rotada[j - 1]; v2 = ruta_rotada[i + 1]; // j-1 -> i+1
                    } else { // k == (j - i)
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n]; // i+1 -> j+1
                    }
                } else if (segment_len == 3) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j];
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 1];
                    } else { // k == (j - i)
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n];
                    }
                } else {
                    // segmento de largo 2: Swap de adyacentes
                    u2 = u1;
                    v2 = v1;
                }

                double d2 = ins.dist[u2][v2];
                
                // Tu formula de costo para la nueva configuración
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Criterio de corte temprano (Poda)
                if (costo_nuevo > costo_actual * p_swap1) {
                    break_temprano = true;
                    break;
                }
            }

            if (break_temprano) continue;

            // 6. Verificar Mejora
            // Usamos tolerancia pequeña para evitar errores de flotante
            if (costo_nuevo < costo_actual - 1e-9) {
                double mejora    = costo_actual - costo_nuevo;
                double candidato = costo - mejora; 

                // Estrategia Best Improvement:
                // Solo guardamos si supera al MEJOR encontrado en esta llamada
                if (candidato < best_move_cost - 1e-9) {
                    best_move_cost = candidato;
                    aux_i = i;
                    aux_j = j;
                }
            }
        }
    }

    // 7. Aplicar el MEJOR movimiento encontrado (si existe)
    if (aux_i != -1 && aux_j != -1) {

        // Aplicar swap: intercambia nodo en posicion aux_i+1 con nodo en aux_j
        std::swap(ruta_rotada[aux_j], ruta_rotada[aux_i + 1]);

        // Volver a la representación original (des-rotar)
        std::vector<int> ciudad_final = ruta_rotada;
        
        // Rotamos a la derecha idx0 posiciones para restaurar
        std::rotate(ciudad_final.begin(),
                    ciudad_final.end() - idx0,
                    ciudad_final.end());

        // Actualizamos el vector original
        ciudad = std::move(ciudad_final);
    }

    return best_move_cost;
}

double DosOpt2_VM(std::vector<int>& ciudad, double costo, const Instance& ins) {
    const double INF = std::numeric_limits<double>::infinity();
    int n = (int)ciudad.size();

    // 1. Validaciones y Configuración
    if (n == 0) return INF;
    double w = std::ceil(0.1 * ins.D_total);
    double nuevo_total = costo; // Costo actual de entrada

    // 2. Verificar nodo 0
    auto it0 = std::find(ciudad.begin(), ciudad.end(), 0);
    if (it0 == ciudad.end()) {
        std::cerr << "DosOpt2_VM: Error, ruta sin nodo 0." << std::endl;
        return INF;
    }

    // 3. Rotar para iniciar en 0 (Trabajar sobre copia local)
    int idx0 = std::distance(ciudad.begin(), it0);
    std::vector<int> ruta_rotada = ciudad;
    std::rotate(ruta_rotada.begin(), ruta_rotada.begin() + idx0, ruta_rotada.end());

    // 4. Precalcular flujo acumulado
    std::vector<double> flujo_acumulado(n, 0.0);
    double flujo = 0.0;
    for (int k = n - 2; k >= 0; --k) {
        flujo += ins.demanda[ruta_rotada[k + 1]];
        flujo_acumulado[k] = flujo;
    }

    // 5. Bucle Principal (First Improvement)
    for (int i = 0; i < n - 2; ++i) {
        
        double flujo_inicial = flujo_acumulado[i];

        for (int j = i + 1; j < n; ++j) {
            
            if (i == 0 && j == n - 1) continue;

            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;

            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            // Evaluar segmento
            int largoSegmento = j - i + 1;
            bool break_temprano = false;

            for (int k = 0; k < largoSegmento; ++k) {
                // --- Arco Original ---
                int u1 = ruta_rotada[i + k];
                int v1 = ruta_rotada[(i + k + 1) % n];
                
                double d1 = ins.dist[u1][v1];
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // --- Arco Invertido (2-Opt Logic) ---
                int u2, v2;
                if (k == 0) {
                    u2 = ruta_rotada[i]; 
                    v2 = ruta_rotada[j]; // i conecta con j
                } else if (k > 0 && k < (j - i)) {
                    u2 = ruta_rotada[j - k + 1]; 
                    v2 = ruta_rotada[j - k]; // Inversion interna
                } else { // k == (j - i)
                    u2 = ruta_rotada[i + 1]; 
                    v2 = ruta_rotada[(j + 1) % n]; // i+1 conecta con j+1
                }

                double d2 = ins.dist[u2][v2];
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Poda (p_opt2)
                if (costo_nuevo > costo_actual * p_opt2) {
                    break_temprano = true;
                    break;
                }
            }

            if (break_temprano) continue;

            // Verificar si mejora el costo actual
            if (costo_nuevo < costo_actual - 1e-9) {
                double mejora = costo_actual - costo_nuevo;
                    
                // --- APLICAR CAMBIO (FIRST IMPROVEMENT) ---
                    
                // 1. Invertir segmento (2-Opt)
                // Equivalente a: ruta_rotada[i+1 : j+1][::-1]
                std::reverse(ruta_rotada.begin() + i + 1, ruta_rotada.begin() + j + 1);

                // 2. Actualizar costo total
                nuevo_total -= mejora;

                // 3. Restaurar rotación original y actualizar 'ciudad'
                std::vector<int> ciudad_final = ruta_rotada;
                    
                // Rotamos a la derecha idx0 posiciones (shift left by n - idx0)
                std::rotate(ciudad_final.begin(), 
                            ciudad_final.end() - idx0, 
                            ciudad_final.end());

                ciudad = std::move(ciudad_final);

                // 4. RETORNO INMEDIATO
                return nuevo_total;
            }
        }
    }

    // Si no encontró ninguna mejora, devuelve el costo original
    return nuevo_total;
}

double DosOptSwap2_VM(std::vector<int>& ciudad, double costo, const Instance& ins) {
    const double INF = std::numeric_limits<double>::infinity();
    int n = (int)ciudad.size();

    // 1. Validaciones y Configuración
    if (n == 0) return INF;
    
    // w = math.ceil(0.1 * sum(demanda)) -> Usamos D_total optimizado
    double w = std::ceil(0.1 * ins.D_total);
    double nuevo_total = costo;

    // 2. Validar nodo 0
    auto it0 = std::find(ciudad.begin(), ciudad.end(), 0);
    if (it0 == ciudad.end()) {
        std::cerr << "DosOptSwap2_VM: Error, ruta sin nodo 0." << std::endl;
        return INF;
    }

    // 3. Rotar ruta (Trabajamos sobre copia 'ruta_rotada')
    int idx0 = std::distance(ciudad.begin(), it0);
    std::vector<int> ruta_rotada = ciudad;
    std::rotate(ruta_rotada.begin(), ruta_rotada.begin() + idx0, ruta_rotada.end());

    // 4. Precalcular flujo acumulado
    std::vector<double> flujo_acumulado(n, 0.0);
    double flujo = 0.0;
    for (int k = n - 2; k >= 0; --k) {
        flujo += ins.demanda[ruta_rotada[k + 1]];
        flujo_acumulado[k] = flujo;
    }

    // 5. Bucle Principal (First Improvement)
    for (int i = 0; i < n - 2; ++i) {
        
        double flujo_inicial = flujo_acumulado[i];

        for (int j = i + 1; j < n; ++j) {
            
            if (i == 0 && j == n - 1) continue;

            double flujo_actual_orig = flujo_inicial;
            double flujo_actual_new  = flujo_inicial;

            double costo_actual = 0.0;
            double costo_nuevo  = 0.0;

            int largoSegmento = j - i + 1;
            bool break_temprano = false;

            // Evaluar segmento afectado por el Swap
            for (int k = 0; k < largoSegmento; ++k) {
                // --- Arco Original ---
                int u1 = ruta_rotada[i + k];
                int v1 = ruta_rotada[(i + k + 1) % n];

                double d1 = ins.dist[u1][v1];
                costo_actual += d1 * (w + flujo_actual_orig);
                flujo_actual_orig -= ins.demanda[v1];

                // --- Arco Nuevo (Swap Logic) ---
                int u2, v2;

                if (largoSegmento >= 4) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j]; // i -> j
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 2]; // j -> i+2
                    } else if (k > 1 && k < (j - i - 1)) {
                        u2 = ruta_rotada[i + k]; v2 = ruta_rotada[i + k + 1]; // intermedios sin cambios
                    } else if (k == (j - i - 1)) {
                        u2 = ruta_rotada[j - 1]; v2 = ruta_rotada[i + 1]; // j-1 -> i+1
                    } else { // k == (j - i)
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n]; // i+1 -> j+1
                    }
                } 
                else if (largoSegmento == 3) {
                    if (k == 0) {
                        u2 = ruta_rotada[i];     v2 = ruta_rotada[j];
                    } else if (k == 1) {
                        u2 = ruta_rotada[j];     v2 = ruta_rotada[i + 1];
                    } else { // k == 2
                        u2 = ruta_rotada[i + 1]; v2 = ruta_rotada[(j + 1) % n];
                    }
                } 
                else { // largoSegmento == 2 (Adyacentes)
                    u2 = u1; v2 = v1; 
                }

                double d2 = ins.dist[u2][v2];
                costo_nuevo += d2 * (w + flujo_actual_new);
                flujo_actual_new -= ins.demanda[v2];

                // Poda (p_swap2)
                if (costo_nuevo > costo_actual * p_swap2) {
                    break_temprano = true;
                    break;
                }
            }

            if (break_temprano) continue;

            // Verificar mejora local
            if (costo_nuevo < costo_actual) {
                double mejora = costo_actual - costo_nuevo;
                
                    
                // --- APLICAR CAMBIO ---
                    
                // 1. Realizar el Swap: ruta[j] <-> ruta[i+1]
                std::swap(ruta_rotada[j], ruta_rotada[i + 1]);

                // 2. Actualizar costo
                nuevo_total -= mejora;

                // 3. Restaurar la rotación original y actualizar 'ciudad'
                std::vector<int> ciudad_final = ruta_rotada;
                // Rotar a la derecha 'idx0' posiciones
                std::rotate(ciudad_final.begin(), 
                            ciudad_final.end() - idx0, 
                            ciudad_final.end());
                    
                ciudad = std::move(ciudad_final);

                // 4. RETORNO INMEDIATO
                return nuevo_total;
            }
        }
    }

    // Si no encontró mejoras, retorna el costo original (que ahora está en nuevo_total)
    return nuevo_total;
}


// ========= PERTURBACIONES ========= 

// Perturbación 1 (Baja): Se elige una ciudad aleatoria y se intercambia con la ciudad siguiente en la ruta
void perturbation1(std::vector<int>& ciudad) {
    int n = ciudad.size();
    
    // Seguridad: si el vector está vacío o tiene 1 elemento, no hacemos nada
    if (n < 2) return;

    int i = rand() % n;
    int j = (i + 1) % n;

    // std::cout << "[Perturbacion 1] Intercambiando pos " << i << " (Nodo " << ciudad[i] << ")"
    //           << " con pos " << j << " (Nodo " << ciudad[j] << ")" << std::endl;

    // Intercambio
    std::swap(ciudad[i], ciudad[j]);
}

// Perturbación 2 (Baja): Se elige una ciudad aleatoria y se intercambia con la ciudad anterior en la ruta
void perturbation2(std::vector<int>& ciudad) {
    int n = ciudad.size();
    if (n < 2) return;

    int i = rand() % n;
    int j = (i - 1 + n) % n; 

    // std::cout << "[Perturbacion 2] Intercambiando pos " << i << " (Nodo " << ciudad[i] << ")"
    //           << " con pos " << j << " (Nodo " << ciudad[j] << ")" << std::endl;

    // Intercambio
    std::swap(ciudad[i], ciudad[j]);
}

// Perturbación 3 (Media): Se eligen dos ciudades aleatorias y las intercambia
void perturbation3(std::vector<int>& ciudad) {
    int n = ciudad.size();

    if (n < 2) return;

    int i = 0;
    int j = 0;

    while (i == j) {
        i = rand() % n;
        j = rand() % n;
    }

    // std::cout << "[Perturbacion 3] Intercambiando pos " << i << " (Nodo " << ciudad[i] << ")"
    //           << " con pos " << j << " (Nodo " << ciudad[j] << ")" << std::endl;

    // Intercambio
    std::swap(ciudad[i], ciudad[j]);
}

// Perturbación 4 (Alta): Se eligen dos puntos aleatorios e invierte las ciudades entremedio
void perturbation4(std::vector<int>& ciudad) {
    int n = ciudad.size();
    
    if (n < 2) return;

    int i = 0;
    int j = 0;

    while (i >= j) {
        i = rand() % n;
        j = rand() % n;
    }

    // std::cout << "[Perturbacion 4] Invirtiendo segmento de pos " << i 
    //           << " a " << (j - 1) << std::endl;

    // Invertir el segmento
    std::reverse(ciudad.begin() + i, ciudad.begin() + j);
}

void perturbation5(std::vector<int>& ciudad) {
    int n = ciudad.size();
    if (n < 2) return;

    auto it = std::find(ciudad.begin(), ciudad.end(), 0);
    
    if (it == ciudad.end()) return; 

    int i = std::distance(ciudad.begin(), it);
    int j = i;

    while (i == j) {
        j = rand() % n;
    }

    // std::cout << "[Perturbacion 5] Moviendo Deposito (0) de pos " << i 
    //           << " a pos " << j << std::endl;

    int valor_deposito = *it; 
    ciudad.erase(it);

    // Cambio con depósito
    ciudad.insert(ciudad.begin() + j, valor_deposito);
}


// ========== CRITERIOS DE ACEPTACIÓN ===========

// Criterio de Aceptación CILS
std::vector<int> CILS(const std::vector<int>& s, const std::vector<int>& s_mejor, double costoMejor, double costo_candidato) {
    double diferencia = std::abs(costoMejor - costo_candidato) / costoMejor;

    if (diferencia > cils) {
        return s_mejor;   
    }

    return s;
}

// Criterio de aceptación SA
std::vector<int> SA(const std::vector<int>& s,const std::vector<int>& s_mejor,double costoMejor,double costo_candidato,double T,std::mt19937& rng){
    double delta = costo_candidato - costoMejor;
    double prob = 0.0;

    if (T > 0.0) {
        prob = std::exp(-(delta) / T);
    }

    std::uniform_real_distribution<double> dist(0.0, 1.0);
    double r = dist(rng);

    if (r > prob) {
        return s_mejor; 
    }

    return s;
}

// Criterio de aceptación TA
std::vector<int> TA(const std::vector<int>& s,const std::vector<int>& s_mejor,double costoMejor,double costo_candidato,double tau){
    double delta = costo_candidato - costoMejor;

    if (delta > tau) {
        return s_mejor;  
    }

    return s;
}

// Criterio de aceptación LAHC
std::vector<int> LAHC(const std::vector<int>& s,const HistoryMap& dic_costos,double costo_candidato,std::mt19937& rng){
    if (dic_costos.empty()) {
        return s;
    }

    std::vector<double> claves;
    claves.reserve(dic_costos.size());
    for (const auto& kv : dic_costos) {
        claves.push_back(kv.first); 
    }

    std::uniform_int_distribution<int> distIndex(0, (int)claves.size() - 1);
    int idx = distIndex(rng);
    double clave_aleatoria = claves[idx];

    const std::vector<int>& ruta_hist = dic_costos.at(clave_aleatoria);

    if (costo_candidato > clave_aleatoria) {
        return ruta_hist;  
    }

    return s;
}

struct ResultadoILS {
    double mejorCosto;
    double tiempoTotal;
    int iteraciones;
};


    
// Función Principal ILS
ResultadoILS ILS(const Instance& ins, int semilla, const Params& params) {
    std::cout << "INICIO DE CODIGO" << std::endl;

    // 1. Configuración de Parámetros
    double T = params.T;
    double alpha_t = params.alpha_t;
    double p_tau = params.p_tau;
    double alpha_tau = params.alpha_tau;

    int n = ins.n;
    
    // Semilla Random
    srand(semilla);
    std::mt19937 rng(semilla);

    // Inicio Cronómetro
    auto inicioTiempo = std::chrono::high_resolution_clock::now();

    // 2. Solución Inicial
    std::vector<int> s = construirSolucionInicial(ins, rng);
    double costo_candidato = costoTotal(s, ins);
    
    // Aplicamos DosOpt inicial (Asumiendo que DosOpt es una funcion void que modifica s)
    costo_candidato = DosOpt_VM(s, costo_candidato, ins); 

    std::vector<int> s_mejor = s; // Copia automatica
    double costoMejor = costo_candidato;
    std::vector<int> s_global = s_mejor;
    double costoGlobal = costoMejor;
    double tau = p_tau * costoMejor;

    // Listas para estadísticas (opcionales en C++ si no graficas)
    std::vector<double> lista_costos;
    std::vector<double> lista_costosMejores;
    // std::vector<std::vector<int>> lista_soluciones; // Opcional, consume mucha RAM

    lista_costos.push_back(costoMejor);
    lista_costosMejores.push_back(costoMejor);
    // lista_soluciones.push_back(s_mejor);

    // Mapa de Mejores Rutas (Elite)
    // Clave: Costo (int), Valor: Ruta
    HistoryMap mejores_rutas;
    mejores_rutas[costoMejor] = s_mejor;

    std::cout << "-------------------------------------------------------------------------------------" << std::endl;
    std::cout << "Costo Inicial: " << costoMejor << std::endl;
    // Imprimir ruta inicial
    std::cout << "Ruta Inicial: [ ";
    for(int x : s_mejor) std::cout << x << " ";
    std::cout << "]" << std::endl;
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;

    int i = 0; // Contador reinicios
    int iter = 0;
    double tiempo = 0.0;

    // 3. Bucle Principal
    while (tiempo <= timeLimit && iter < iterMax) { // Usando var global tiempo_maximo_
        // --- PERTURBACIÓN ---
        double prob_acep_pert = (double)rand() / RAND_MAX;
        if (prob_acep_pert <= p_pert_) { // p_pert_ global
            double prob_per = (double)rand() / RAND_MAX;
            
            if (prob_per <= p_per1_) perturbation1(s);
            else if (prob_per <= p_per2_ + p_per1_) perturbation2(s);
            else if (prob_per <= p_per3_ + p_per2_ + p_per1_) perturbation3(s);
            else if (prob_per <= p_per4_ + p_per3_ + p_per2_ + p_per1_) perturbation4(s);
            else perturbation5(s);
        }

        // Recalcular costo tras perturbación
        costo_candidato = costoTotal(s, ins);

        // --- BÚSQUEDA LOCAL ---
        double prob_acep_bl = (double)rand() / RAND_MAX;
        int aux = 0;

        if (prob_acep_bl <= p_bl) {
            double prob_bl = (double)rand() / RAND_MAX;

            if (prob_bl <= p_bus1_) {
                costo_candidato = DosOpt_VM(s, costo_candidato, ins);
                aux = 1;
            } else if (prob_bl <= p_bus2_ + p_bus1_) {
                costo_candidato = DosOpt1_VM(s, costo_candidato, ins); 
                // std::cout << "2-Opt Mejor de la Original" << std::endl;
                aux = 2;
            } else if (prob_bl <= p_bus3_ + p_bus2_ + p_bus1_) {
                costo_candidato = DosOpt2_VM(s, costo_candidato, ins);
                aux = 3;
            } else if (prob_bl <= p_bus4_ + p_bus3_ + p_bus2_ + p_bus1_) {
                costo_candidato = DosOptSwap_VM(s, costo_candidato, ins);
                aux = 4;
            } else if (prob_bl <= p_bus5_ + p_bus4_ + p_bus3_ + p_bus2_ + p_bus1_) {
                costo_candidato = DosOptSwap1_VM(s, costo_candidato, ins); 
                aux = 5;
            } else {
                costo_candidato = DosOptSwap2_VM(s, costo_candidato, ins);
                aux = 6;
            }
        }

        // --- ACTUALIZAR MEJOR GLOBAL ---
        // Tolerancia para floats
        if (costo_candidato < costoMejor - 1e-9) {
            s_mejor = s;
            costoMejor = costo_candidato;
            if (costoMejor < costoGlobal) {
                s_global = s_mejor;
                costoGlobal = costoMejor;
            }
        }

        // --- ACTUALIZAR LISTA ELITE ---
        int costo_int = (int)costo_candidato;
        if (mejores_rutas.count(costo_int) > 0) {
            // Ya hay una ruta con ese costo: no se inserta (evita que la élite se encoja
            // al borrar al peor y reemplazar una clave existente)
        } else if (mejores_rutas.size() < eliteSize) {
            mejores_rutas[costo_int] = s;
        } else {
            // Encontrar el peor (maximo costo) en el mapa
            // rbegin() da el ultimo elemento (mayor clave en map ordenado)
            int max_costo_actual = mejores_rutas.rbegin()->first;
            
            if (costo_int < max_costo_actual) {
                mejores_rutas.erase(max_costo_actual); // Eliminar el peor
                mejores_rutas[costo_int] = s;          // Insertar el nuevo
            }
        }

        // --- CRITERIOS DE ACEPTACIÓN ---
        if (ca == 0) {
            s = CILS(s, s_mejor, costoMejor, costo_candidato);
        } else if (ca == 1) {
            s = SA(s, s_mejor, costoMejor, costo_candidato, T, rng); // Descomenta si tienes SA
        } else if (ca == 2) {
            s = TA(s, s_mejor, costoMejor, costo_candidato, tau); // Descomenta si tienes TA
        } else if (ca == 3) {
            s = LAHC(s, mejores_rutas, costo_candidato, rng); // Descomenta si tienes LAHC
        }

        // Enfriamiento
        T = T * alpha_t;
        tau = tau * alpha_tau;

        // --- REINICIO (Restart) ---
        if (iter > 0 && iter % it_rei == 0) {
            double prob_reinicio = (double)rand() / RAND_MAX;

            if (prob_reinicio <= p_rei) {
                // Reinicio Total
                s = construirSolucionInicial(ins, rng);
                costo_candidato = costoTotal(s, ins);
                std::cout << "Reinicio Ruta Completa: [";
                for(int node : s) std::cout << node << " ";    
                std::cout << "]" << std::endl;
                std::cout << "Costo Reinicio: " << costo_candidato << std::endl;
                double prob_rei_ca = (double)rand() / RAND_MAX;
                if (prob_rei_ca <= p_rei_ca) {
                    if (ca == 1) {
                        T = params.T;
                        std::cout << "Se reinicio la Temperatura con " << T << std::endl;
                    } else if (ca == 2) {
                        tau = p_tau * costoMejor;
                        std::cout << "Se reinicio el tau con " << tau << std::endl;
                    }
                }
                
                double prob_rei_elite = (double)rand() / RAND_MAX;
                if (prob_rei_elite <= p_rei_elite) {
                    mejores_rutas.clear();
                    mejores_rutas[(int)costo_candidato] = s;   // clave = costo real de la ruta guardada
                }
            } else if (prob_reinicio <= p_rei1 + p_rei) {
                // Reinicio Parcial (Random de elite)
                // Convertir mapa a vector de iteradores para elegir random
                auto it = mejores_rutas.begin();
                std::advance(it, rand() % mejores_rutas.size());
                
                costo_candidato = it->first;
                s = it->second; // Copia
                costo_candidato = costoTotal(s, ins);
                
            } else {
                // Sin Reinicio (El mejor de elite)
                costo_candidato = mejores_rutas.begin()->first; // El menor (begin en map ordenado)
                s = mejores_rutas.begin()->second;
                costo_candidato = costoTotal(s, ins);
            }

            // Intensificación post-reinicio
            // Nota: El orden importa si las funciones modifican s. 
            // Si devuelven costo y modifican s, está bien encadenarlas asi.
            // Asegúrate que las firmas coincidan (ej: DosOpt2_VM retorna costo).
            costo_candidato = DosOptSwap2_VM(s, costo_candidato, ins);
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DOS2:" << costo_candidato << std::endl; 
            costo_candidato = DosOpt2_VM(s, costo_candidato, ins);
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DO2:" << costo_candidato << std::endl; 
            costo_candidato = DosOptSwap1_VM(s, costo_candidato, ins); // Ajustar firma
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DOS1:" << costo_candidato << std::endl; 
            costo_candidato = DosOpt1_VM(s, costo_candidato, ins);     // Ajustar firma
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DO1:" << costo_candidato << std::endl; 
            costo_candidato = DosOptSwap_VM(s, costo_candidato, ins);
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DOS:" << costo_candidato << std::endl; 
            costo_candidato = DosOpt_VM(s, costo_candidato, ins);      // Ajustar firma
            std::cout << "Ruta" << std::endl;
            for(int node : s) std::cout << node << " ";
            std::cout << "Costo DO:" << costo_candidato << std::endl; 

            costoMejor = costo_candidato;
            s_mejor = s;
            i++; // contador reinicios

            if (costoMejor < costoGlobal){
                costoGlobal = costoMejor;
                s_global = s_mejor;
            }
        }

        // Guardar Stats
        lista_costos.push_back(costo_candidato);
        lista_costosMejores.push_back(costoMejor);

        // Actualizar Tiempo
        auto finTiempo = std::chrono::high_resolution_clock::now();
        std::chrono::duration<double> duration = finTiempo - inicioTiempo;
        tiempo = duration.count();
        
        iter++;
    }

    double costoComprobado = costoTotal(s_global, ins);
    // 4. Resultados Finales
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;
    std::cout << "Mejor Ruta Global: [ ";
    for(int node : s_global) std::cout << node << " ";
    std::cout << "]" << std::endl;
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;
    std::cout << "Mejor Costo Global: " << costoGlobal << std::endl;
    std::cout << "Mejor Costo Global (Comprobado): " << costoComprobado << std::endl;
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;
    std::cout << "Cantidad de Iteraciones Logradas: " << iter << std::endl;
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;
    std::cout << "Tiempo : " << std::fixed << std::setprecision(6) << tiempo << " s" << std::endl;
    std::cout << "-------------------------------------------------------------------------------------" << std::endl;

    return {(double)costoGlobal};
}


// streambuf que descarta todo lo que se escribe (silencia cout)
struct NullBuf : std::streambuf {
    int overflow(int c) override { return c; }
};

int main(int argc, char* argv[]) {
    string instancia_path = "";
    int semilla_base = 0;
    Params p; // Cargamos valores por defecto

    for (int i = 1; i < argc; i++) {
        string arg = argv[i];
        if (arg.substr(0, 2) == "--" && i + 1 < argc) {
            string key = arg.substr(2);
            string val = argv[++i];

            try {
                // Control
                if (key == "instancia")      instancia_path = val;
                else if (key == "semilla")   semilla_base = stoi(val);
                else if (key == "bks")       bks = stod(val);
                else if (key == "timeLimit") timeLimit = stod(val);
                else if (key == "iterMax")   iterMax = stoi(val);
                else if (key == "verbose")   verbose = (stoi(val) != 0);
                
                // SA / TA
                else if (key == "T")         p.T = stod(val);
                else if (key == "alpha_t")   p.alpha_t = stod(val);
                else if (key == "p_tau")     p.p_tau = stod(val);
                else if (key == "alpha_tau") p.alpha_tau = stod(val);

                // VMC
                else if (key == "p_vmc1")    p_vmc1 = stod(val);
                else if (key == "p_vmc2")    p_vmc2 = stod(val);
                else if (key == "p_vmc3")    p_vmc3 = stod(val);
                else if (key == "p_vmc4")    p_vmc4 = stod(val);
                else if (key == "p_vmc5")    p_vmc5 = stod(val);

                // ILS y BL
                else if (key == "cils")      cils = stod(val);
                else if (key == "p_pert" || key == "p_pert_")   p_pert_ = stod(val);
                else if (key == "p_bl")      p_bl = stod(val);

                // Perturbaciones
                else if (key == "p_per1" || key == "p_per1_")   p_per1_ = stod(val);
                else if (key == "p_per2" || key == "p_per2_")   p_per2_ = stod(val);
                else if (key == "p_per3" || key == "p_per3_")   p_per3_ = stod(val);
                else if (key == "p_per4" || key == "p_per4_")   p_per4_ = stod(val);
                else if (key == "p_per5" || key == "p_per5_")   p_per5_ = stod(val);

                // Búsquedas
                else if (key == "p_bus1" || key == "p_bus1_")   p_bus1_ = stod(val);
                else if (key == "p_bus2" || key == "p_bus2_")   p_bus2_ = stod(val);
                else if (key == "p_bus3" || key == "p_bus3_")   p_bus3_ = stod(val);
                else if (key == "p_bus4" || key == "p_bus4_")   p_bus4_ = stod(val);
                else if (key == "p_bus5" || key == "p_bus5_")   p_bus5_ = stod(val);
                else if (key == "p_bus6" || key == "p_bus6_")   p_bus6_ = stod(val);

                // Operadores
                else if (key == "p_opt")     p_opt = stod(val);
                else if (key == "p_swap")    p_swap = stod(val);
                else if (key == "p_opt1")    p_opt1 = stod(val);
                else if (key == "p_swap1")   p_swap1 = stod(val);
                else if (key == "p_opt2")    p_opt2 = stod(val);
                else if (key == "p_swap2")   p_swap2 = stod(val);

                // Reinicio y Elite
                else if (key == "eliteSize") eliteSize = stoi(val);
                else if (key == "ca")        ca = stoi(val);
                else if (key == "it_T")      it_T = stoi(val);
                else if (key == "it_tau")    it_tau = stoi(val);
                else if (key == "it_rei")    it_rei = stoi(val);
                else if (key == "p_rei")     p_rei = stod(val);
                else if (key == "p_rei1")    p_rei1 = stod(val);
                else if (key == "p_rei2")    p_rei2 = stod(val);
                else if (key == "p_rei_ca")  p_rei_ca = stod(val);
                else if (key == "p_rei_elite") p_rei_elite = stod(val);
                else cerr << "[WARN] parametro desconocido: --" << key << endl;

            } catch (...) {
                cerr << "Error en parametro: " << key << endl;
            }
        }
    }

    if (verbose) {
        cerr << "[PARAMS] T=" << p.T << " alpha_t=" << p.alpha_t
             << " p_tau=" << p.p_tau << " alpha_tau=" << p.alpha_tau
             << " vmc=" << p_vmc1 << "," << p_vmc2 << "," << p_vmc3 << "," << p_vmc4 << "," << p_vmc5
             << " cils=" << cils << " p_pert=" << p_pert_
             << " per=" << p_per1_ << "," << p_per2_ << "," << p_per3_ << "," << p_per4_ << "," << p_per5_
             << " p_bl=" << p_bl
             << " bus=" << p_bus1_ << "," << p_bus2_ << "," << p_bus3_ << "," << p_bus4_ << "," << p_bus5_ << "," << p_bus6_
             << " opt=" << p_opt << "," << p_swap << "," << p_opt1 << "," << p_swap1 << "," << p_opt2 << "," << p_swap2
             << " elite=" << eliteSize << " ca=" << ca
             << " rei=" << p_rei << "," << p_rei1 << "," << p_rei2 << " it_rei=" << it_rei
             << " p_rei_ca=" << p_rei_ca << " p_rei_elite=" << p_rei_elite
             << " timeLimit=" << timeLimit << " iterMax=" << iterMax << " bks=" << bks << endl;
    }

    streambuf* coutOriginal = cout.rdbuf();
    NullBuf nullBuf;
    if (!verbose) cout.rdbuf(&nullBuf);

    // --- BUCLE DE EJECUCIÓN (iRACE stability) ---
    double suma_gap = 0.0;
    int iteraciones = 10;

    for (int i = 0; i < iteraciones; i++) {
        Instance ins;
        if (!loadInstance(instancia_path, ins)) {
            cout.rdbuf(coutOriginal);   // nullBuf se destruye al salir de main
            return 1;
        }

        // Llamada a ILS con el struct poblado
        ResultadoILS res = ILS(ins, semilla_base + i, p);

        // Cálculo del GAP:
        double gap = ((res.mejorCosto - bks) / bks) * 100.0;
        suma_gap += gap;
    }

    cout.rdbuf(coutOriginal);
    cout << fixed << setprecision(6) << (suma_gap / iteraciones) << endl;
    return 0;
}