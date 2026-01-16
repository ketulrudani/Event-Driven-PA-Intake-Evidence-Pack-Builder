import { IsOptional, IsString, IsObject } from 'class-validator';

export class CreatePaRequestDto {
  @IsOptional()
  @IsString()
  request_id?: string;

  @IsOptional()
  @IsObject()
  metadata?: Record<string, any>;
}
