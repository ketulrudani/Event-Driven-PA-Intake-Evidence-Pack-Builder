import { Injectable, LoggerService } from '@nestjs/common';

@Injectable()
export class StructuredLogger implements LoggerService {
  log(message: string, context?: string, meta?: any) {
    const logEntry = {
      timestamp: new Date().toISOString(),
      level: 'INFO',
      message,
      context: context || 'app',
      ...meta,
    };
    console.log(JSON.stringify(logEntry));
  }

  error(message: string, trace?: string, context?: string, meta?: any) {
    const logEntry = {
      timestamp: new Date().toISOString(),
      level: 'ERROR',
      message,
      context: context || 'app',
      trace,
      ...meta,
    };
    console.error(JSON.stringify(logEntry));
  }

  warn(message: string, context?: string, meta?: any) {
    const logEntry = {
      timestamp: new Date().toISOString(),
      level: 'WARN',
      message,
      context: context || 'app',
      ...meta,
    };
    console.warn(JSON.stringify(logEntry));
  }

  debug(message: string, context?: string, meta?: any) {
    const logEntry = {
      timestamp: new Date().toISOString(),
      level: 'DEBUG',
      message,
      context: context || 'app',
      ...meta,
    };
    console.debug(JSON.stringify(logEntry));
  }
}
