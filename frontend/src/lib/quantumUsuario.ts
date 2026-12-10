// Quién mira los escenarios guardados (solo para mostrar «Archivar»; en local el backend es quien autoriza). Sin importar el cliente de sesión
// (Google / acceso de desarrollo): el paquete de Pages no debe llevarlo.
import { AUTOR_NAVEGADOR } from "./quantumEscenariosLocal";
import { USER_STORAGE_KEY } from "./sesionClaves";

export interface UsuarioEscenarios { email: string; is_admin: boolean }

/** Con el motor en el navegador, cada escenario guardado es de «Este navegador» y quien lo usa puede editarlo y archivarlo. */
export const USUARIO_NAVEGADOR: UsuarioEscenarios = { email: AUTOR_NAVEGADOR, is_admin: true };

export function usuarioDeEscenarios(motorEnNavegador: boolean): UsuarioEscenarios | null {
  if (motorEnNavegador) return USUARIO_NAVEGADOR;
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(USER_STORAGE_KEY);
    const u = raw ? (JSON.parse(raw) as Partial<UsuarioEscenarios>) : null;
    return u && typeof u.email === "string" ? { email: u.email, is_admin: u.is_admin === true } : null;
  } catch {
    return null;
  }
}
