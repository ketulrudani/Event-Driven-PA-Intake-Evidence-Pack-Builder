import { Controller, Get, Query } from '@nestjs/common';
import { AuditService } from './audit.service';

@Controller('audit')
export class AuditController {
  constructor(private readonly auditService: AuditService) {}

  @Get()
  async getAuditLog(@Query('request_id') requestId?: string) {
    return await this.auditService.getAuditLog(requestId);
  }
}
