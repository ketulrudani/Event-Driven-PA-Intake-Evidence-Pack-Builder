import { Module } from '@nestjs/common';
import { PaRequestsController } from './pa-requests.controller';
import { PaRequestsService } from './pa-requests.service';
import { AuditModule } from '../audit/audit.module';

@Module({
  controllers: [PaRequestsController],
  providers: [PaRequestsService],
  imports: [AuditModule],
})
export class PaRequestsModule {}
