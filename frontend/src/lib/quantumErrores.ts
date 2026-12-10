// Errores de DAI Quantum compartidos por el transporte HTTP y el motor del navegador (sin dependencias de red ni de DOM).
import { NeuralError } from "./neural";

/** 422 del backend (`{detail: {campo, mensaje}}`) o error de palanca del motor en el navegador: el mensaje ya está redactado para el usuario y `campo` dice qué parte del escenario lo causó. */
export class ErrorValidacion extends NeuralError {
  readonly campo: string;
  constructor(campo: string, mensaje: string) {
    super(422, mensaje);
    this.name = "ErrorValidacion";
    this.campo = campo;
  }
}
