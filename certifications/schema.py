from typing import Optional

from ninja import schema
from datetime import datetime
from uuid import UUID
from pydantic import ConfigDict 

class InputSchema(schema.Schema):
    model_config = ConfigDict(str_strip_whitespace=True)
class CertificationSchemaOut(InputSchema):
    id : UUID
    name: str
    description: str
    required_for_trade: str
    organisation: str
    created_at: datetime
    created_by: str
    
    @staticmethod
    def resolve_organisation(obj):
        return obj.organisation.name
    
    @staticmethod
    def resolve_created_by(obj):
        return obj.created_by.name


class MessageSchema(InputSchema):
    message: str
    
class CertificationSchemaIn(InputSchema):
    name: str
    required_for_trade : str = ""
    description: str
    

class CertifiactionResponseSchemaIn(InputSchema):
    # The worker is whoever is signed in, so `name` isn't needed any more (kept optional so old clients still work).
    name : Optional[str] = None
    expiration_date :datetime
    type : str = ""
    certificate_number : str 
    
class CertifiactionResponseSchemaOut(InputSchema):
    # id: approve/reject need it to say which submission
    id : UUID
    name :str
    certification :str
    certification_id : UUID
    submitted_at : datetime
    expiration_date :datetime
    type : str 
    status : str
    certificate_number : str 
    
    @staticmethod
    def resolve_certification(obj):
        return obj.certification.name
    
    @staticmethod
    def resolve_name(obj):
        return obj.name.name

    @staticmethod
    def resolve_submitted_at(obj):
        return obj.created_at

class acceptIn(InputSchema):
    id : UUID
    
    
    
    
        

    


        