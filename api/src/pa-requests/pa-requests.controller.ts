import {
  Controller,
  Post,
  Get,
  Body,
  Param,
  Headers,
  HttpCode,
  HttpStatus,
} from '@nestjs/common';
import { PaRequestsService } from './pa-requests.service';
import { CreatePaRequestDto } from './dto/create-pa-request.dto';
import { UploadDocumentDto } from './dto/upload-document.dto';

@Controller('pa-requests')
export class PaRequestsController {
  constructor(private readonly paRequestsService: PaRequestsService) {}

  @Post()
  @HttpCode(HttpStatus.CREATED)
  async createPaRequest(@Body() createDto: CreatePaRequestDto) {
    return await this.paRequestsService.createPaRequest(createDto);
  }

  @Post(':request_id/documents')
  @HttpCode(HttpStatus.ACCEPTED)
  async uploadDocument(
    @Param('request_id') requestId: string,
    @Body() uploadDto: UploadDocumentDto,
    @Headers('idempotency-key') idempotencyKey?: string,
  ) {
    return await this.paRequestsService.uploadDocument(
      requestId,
      uploadDto.document_text,
      idempotencyKey,
    );
  }

  @Get(':request_id')
  async getPaRequest(@Param('request_id') requestId: string) {
    return await this.paRequestsService.getPaRequest(requestId);
  }
}
